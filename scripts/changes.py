"""Conservative review deltas. A diff is a work list, never permission to publish."""

import json
import zipfile
from copy import deepcopy

from course import MARK, filehash, fingerprint, parse


def quiz_basis(media):
    """Bind every property other than plain feedback for incorrect choices."""
    stripped = deepcopy(media)
    feedback = {}
    for name, (spec, _) in stripped.items():
        payload = spec.get("payload")
        if not (
            spec.get("engine") == "activity"
            and isinstance(payload, dict)
            and payload.get("kind") == "quiz"
        ):
            continue
        for i, item in enumerate(payload.get("questions", []), 1):
            hints = item.get("choice_feedback")
            answer = item.get("answer")
            if not (
                isinstance(hints, list)
                and len(hints) == len(item.get("choices", []))
                and type(answer) is int
                and 0 <= answer < len(hints)
                and all(
                    isinstance(v, str) and (v.strip() or j == answer)
                    for j, v in enumerate(hints)
                )
            ):
                continue
            for j, hint in enumerate(hints):
                if j != answer:
                    feedback.setdefault(name, []).append([i, j + 1, hint])
                    hints[j] = None
    return {"core": fingerprint(stripped), "wrong": feedback} if feedback else None


def caption_basis(media):
    """Exclude only descriptions of named built-in interactive components."""
    masked, labels = {}, {}
    for key, (spec, asset) in media.items():
        row = dict(spec)
        if (
            row.get("engine") in ("echarts", "activity", "parameter", "functions")
            and "image" not in row
            and "spec" not in row
            and isinstance(row.get("description"), str)
            and row["description"].strip()
        ):
            labels[key] = row.pop("description")
        masked[key] = [row, asset]
    return {"core": fingerprint(masked), "labels": labels} if labels else None


def quiz_asset(arc, name, basis=quiz_basis):
    """A new text changes the embedded asset hash. Compare its other fields byte-for-value."""
    if arc.getinfo(name).file_size > 2_000_000:
        return name
    with arc.open(name) as f:
        if f.read(1) != b"{":
            return name
    try:
        wrapper = json.loads(arc.read(name))
        spec = wrapper.pop("spec", None)
        if isinstance(spec, dict):
            masked = basis({"native": [spec, None]})
            if masked:
                return fingerprint([wrapper, masked["core"]])
    except (TypeError, AttributeError, ValueError, RecursionError):
        pass
    return name


def snapshot(work, task, plan, draft):
    proof = work / "checks" / task["id"]
    receipt = parse(proof / "check.json")
    # Compare the compiled language actually taught, including all citations. Fixed
    # navigation strings may have been supplied in different words before compilation.
    units = []
    for section in draft["sections"]:
        media = {}
        for name in MARK.findall(section["body"]):
            item = draft["visuals"][name]
            media[name] = [
                item,
                filehash(work / item["image"]) if "image" in item else None,
            ]
        units.append(
            {
                "key": fingerprint(
                    [section.get(k) for k in ("title", "path", "items")]
                ),
                "board": fingerprint([section["body"], section.get("citations")]),
                "talk": fingerprint(section["turns"]),
                "spoken": fingerprint(
                    [
                        {
                            k: v
                            for k, v in row.items()
                            if k not in ("start_at", "based_on")
                        }
                        for row in section["turns"]
                    ]
                ),
                "anchors": [
                    [row.get("start_at"), row.get("based_on")]
                    for row in section["turns"]
                ],
                "visual": fingerprint(media),
                "quiz": quiz_basis(media),
                "caption": caption_basis(media),
            }
        )
    meta = {
        k: v
        for k, v in task.items()
        if k not in ("title", "tags", "task_sha256", "path")
    }
    context = {
        k: draft.get(k)
        for k in (
            "teaching_language",
            "citation_language",
            "public_work",
            "summary",
            "closing",
            "_references",
            "_question_review",
            "_dialogue",
            "_workshop",
            "model",
        )
    }
    # An unknown resource change (including changed renderer or graphic bytes) must
    # never be treated as an addition of a known licence file.
    from native import CHART_CREDITS_HASH, VIEWER_CREDITS_HASH

    notices = {CHART_CREDITS_HASH, VIEWER_CREDITS_HASH}
    with zipfile.ZipFile(proof / "lesson.ridoc") as arc:
        media = sorted(
            x
            for x in arc.namelist()
            if x.startswith("assets/") and x[7:] not in notices
        )
        docs = sorted(x for x in arc.namelist() if x.startswith("documents/"))
        stable_media = (
            sorted(quiz_asset(arc, name) for name in media)
            if any(u["quiz"] for u in units)
            else media
        )
        caption_media = (
            sorted(quiz_asset(arc, name, caption_basis) for name in media)
            if any(u["caption"] for u in units)
            else media
        )
    return {
        "v": 1,
        "units": units,
        "scope": fingerprint(meta),
        "course": fingerprint(
            [
                task["title"],
                task.get("tags"),
                task.get("path"),
                plan["title"],
                plan.get("overview"),
            ]
        ),
        "context": fingerprint(context),
        "media": fingerprint(media),
        "quiz_media": fingerprint(stable_media),
        "caption_media": fingerprint(caption_media),
        "docs": fingerprint(docs),
        "render": fingerprint([receipt.get(k) for k in ("board_math", "chat_math")]),
    }


def impact(before, after):
    if not before or before.get("v") != after["v"]:
        return {"scope": "full", "reason": "无兼容的旧记录"}
    left, right = before["units"], after["units"]
    if before["scope"] != after["scope"] or [u["key"] for u in left] != [
        u["key"] for u in right
    ]:
        return {"scope": "full", "reason": "来源、目标、结构或条目发生变化"}
    altered = {
        name: [i for i, (a, b) in enumerate(zip(left, right), 1) if a[name] != b[name]]
        for name in ("board", "talk", "visual")
    }
    common = [
        k
        for k in ("course", "context", "media", "docs", "render")
        if before[k] != after[k]
    ]
    changed = sorted(set().union(*altered.values()))
    if changed or set(common) - {"course"}:
        return {
            "scope": "content",
            "units": altered,
            "other": common,
            "also_read": sorted(
                {i + d for i in changed for d in (-1, 1) if 1 <= i + d <= len(right)}
                - set(changed)
            ),
        }
    return {"scope": "presentation", "other": common}


def suggestions(req, entries, template):
    """Copy verified observations only. Every verdict and changed check stays blank."""
    if not entries or req.get("impact", {}).get("scope") != "presentation":
        return {}
    old = entries[-1]
    if old.get("snapshot") is None or old["report"]["status"] != "pass":
        return {}
    from review import validate_report

    validate_report(old, old["report"])
    if old["subject"] != req["subject"]:
        return {}
    # A new reviewer still makes a blind inventory and must explicitly approve
    # the prior observations against this version. Never copy an old verdict.
    prior = old["report"]
    result = {}
    for field in ("sections", "question_value"):
        if field in template and prior.get(field, {}).keys() == template[field].keys():
            result[field] = prior[field]
    result["checks"] = {
        k: v
        for k, v in prior["checks"].items()
        if k
        in (
            "answers_and_methods",
            "subject_reasoning",
            "knowledge_structure",
            "lectures_and_followups",
            "transfer_application",
        )
        and k in template["checks"]
    }
    return result


def locality(work, task, plan, draft):
    """Guard against changes that cannot be attributed to one of the reviewed units."""
    from course import HERE
    from workshop import preparation

    # Rendering code, prepared goals, sources, criteria and final conclusions are global.
    # Draft/deepening prose may have changed. The reviewer sees the revised evidence.
    fields = [
        "summary",
        "closing",
        "teaching_language",
        "citation_language",
        "public_work",
        "_references",
        "_dialogue",
        "model",
        "_verified",
    ]
    recipe = preparation(work, task) if draft.get("_workshop") else None
    protected = [
        task,
        [plan.get(k) for k in ("title", "overview", "mode", "packages")],
        {k: draft.get(k) for k in fields},
        recipe,
        [
            filehash(HERE / name)
            for name in (
                "native.py",
                "review.py",
                "changes.py",
                "repair.py",
                "brief.py",
                "verify.py",
                "teaching.py",
                "board_first.py",
                "playback.cjs",
                "viewer.js",
                "inspect.cjs",
                "chat.cjs",
                "presets.py",
                "citations.py",
                "publication.py",
                "board.py",
                "workshop.py",
            )
        ],
    ]
    return fingerprint(protected)


def graph_ok(graph, size):
    from course import need

    need(
        isinstance(graph, dict)
        and set(graph) == {"roots", "edges", "reason"}
        and isinstance(graph["reason"], str)
        and graph["reason"].strip(),
        "须说明依赖图的核对依据及范围",
    )

    def valid(x):
        return type(x) is int and 1 <= x <= size

    roots, edges = graph["roots"], graph["edges"]
    need(
        isinstance(roots, list)
        and roots
        and all(valid(x) for x in roots)
        and len(set(roots)) == len(roots),
        "标记全部基础条件所在段",
    )
    need(
        isinstance(edges, list)
        and all(
            isinstance(pair, list)
            and len(pair) == 2
            and all(valid(x) for x in pair)
            and pair[0] != pair[1]
            for pair in edges
        ),
        "依赖关系须为 [前提段,使用段] 数组",
    )


def location_scope(req, old, graph, size):
    """An anchor may move without changing the text, references or selected lecture."""
    diff = req["impact"]
    delta = diff.get("units", {})
    ids = delta.get("talk", [])
    if (
        not ids
        or len(ids) == size
        or set(ids).intersection(graph["roots"])
        or delta.get("board")
        or delta.get("visual")
        or diff.get("other")
        or old.get("questions") != req.get("questions")
        or old["sections"] != req["sections"]
    ):
        return None
    report = old["report"]
    if report["status"] != "pass" and not (
        report.get("findings")
        and all(
            f["category"] == "other_issues"
            and f.get("isolated_units")
            and set(f["isolated_units"]) <= set(ids)
            for f in report["findings"]
        )
    ):
        return None
    context = set()
    for unit in ids:
        left = old["snapshot"]["units"][unit - 1]
        right = req["snapshot"]["units"][unit - 1]
        if (
            not left.get("spoken")
            or left["spoken"] != right.get("spoken")
            or left.get("anchors") == right.get("anchors")
        ):
            return None
        context.update(i for i in (unit - 1, unit + 1) if 1 <= i <= size)
    context.update(a for a, b in graph["edges"] if b in ids)
    context.update(b for a, b in graph["edges"] if a in ids)
    touched = []
    for i, entry in enumerate(old["inventory"]["entries"], 1):
        links = report["coverage"][entry["label"]]["sections"]
        if set(links).intersection(ids):
            touched.append(i)
            context.update(links)
    return {
        "baseline": old["seal"],
        "locations_only": True,
        "changed": ids,
        "units": ids,
        "context": sorted(context - set(ids)),
        "coverage": touched,
        "retained": [i for i in range(1, size + 1) if i not in ids],
    }


def caption_scope(req, old, graph, size):
    """A referee must have isolated this exact label fix in the prior signed report."""
    delta = req["impact"].get("units", {})
    edits = delta.get("visual", [])
    findings = old["report"].get("findings", [])
    if (
        len(edits) != 1
        or delta.get("board")
        or delta.get("talk")
        or old["report"]["status"] != "revise"
        or len(findings) != 1
        or req.get("questions") != old.get("questions")
        or req["sections"] != old["sections"]
        or not old.get("snapshot", {}).get("caption_media")
        or req["snapshot"].get("caption_media") != old["snapshot"]["caption_media"]
        or set(req["impact"]["other"]) - {"media", "context", "docs"}
    ):
        return None
    unit = edits[0]
    finding = findings[0]
    fix = finding.get("patch", {})
    if (
        finding["category"] != "visual_issues"
        or finding.get("isolated_units") != [unit]
        or not finding.get("caption_scope")
        or fix.get("kind") != "caption"
    ):
        return None
    key = fix["visual"]
    left = old["snapshot"]["units"][unit - 1].get("caption")
    right = req["snapshot"]["units"][unit - 1].get("caption")
    if (
        not left
        or not right
        or left["core"] != right["core"]
        or left["labels"].get(key) != fix["old"]
        or {**left["labels"], key: fix["new"]} != right["labels"]
    ):
        return None
    # Changed label only. The earlier referee explicitly attested that no
    # prerequisite, claim or scoring rule depends on the wording.
    touched = []
    context = {i for i in (unit - 1, unit + 1) if 1 <= i <= size}
    for i, entry in enumerate(old["inventory"]["entries"], 1):
        row = old["report"]["coverage"][entry["label"]]
        if unit in row["sections"]:
            touched.append(i)
            context.update(row["sections"])
    context.update(a for a, b in graph["edges"] if b == unit)
    context.update(b for a, b in graph["edges"] if a == unit)
    return {
        "baseline": old["seal"],
        "caption_only": True,
        "visual": key,
        "changed": edits,
        "units": edits,
        "context": sorted(context - {unit}),
        "coverage": touched,
        "retained": [i for i in range(1, size + 1) if i != unit],
    }


def feedback_scope(req, old, graph, size):
    """An isolated retry hint cannot change the underlying answer or its shared dependencies."""
    delta = req["impact"].get("units", {})
    edits = delta.get("visual", [])
    if (
        len(edits) != 1
        or delta.get("board")
        or delta.get("talk")
        or old["report"]["status"] != "pass"
        or req.get("questions") != old.get("questions")
        or req["sections"] != old["sections"]
        or not old.get("snapshot", {}).get("quiz_media")
        or old["snapshot"]["quiz_media"] != req["snapshot"].get("quiz_media")
        or "render" in req["impact"]["other"]
    ):
        return None
    unit = edits[0]
    before = old["snapshot"]["units"][unit - 1].get("quiz")
    after = req["snapshot"]["units"][unit - 1].get("quiz")
    if (
        unit in graph["roots"]
        or not before
        or not after
        or before["core"] != after["core"]
        or before["wrong"] == after["wrong"]
    ):
        return None
    links = {
        i: old["report"]["coverage"][entry["label"]]["sections"]
        for i, entry in enumerate(old["inventory"]["entries"], 1)
    }
    touched = [i for i, ids in links.items() if unit in ids]
    if not touched:
        return None
    # Read every shared answer, immediate premise, all uses and the two transitions.
    # Only the hint changes. Keep the existing answer-to-section bindings immutable.
    uses = {unit}
    while True:
        more = {b for a, b in graph["edges"] if a in uses}
        if more <= uses:
            break
        uses.update(more)
    if uses.intersection(graph["roots"]):
        return None
    nearby = {i for i in (unit - 1, unit + 1) if 1 <= i <= size}
    nearby.update(a for a, b in graph["edges"] if b == unit)
    nearby.update(n for i in touched for n in links[i])
    return {
        "baseline": old["seal"],
        "feedback_only": True,
        "changed": [unit],
        "units": [unit],
        "context": sorted((nearby | uses) - {unit}),
        "coverage": touched,
        "retained": [i for i in range(1, size + 1) if i != unit],
    }


def focus(req, entries):
    """A prior independent review is a prerequisite. Ambiguity always widens scope."""
    from review import validate_report

    if not entries or req.get("impact", {}).get("scope") == "full":
        return None
    old = entries[-1]
    if (
        not req.get("guard")
        or req["guard"] != old.get("guard")
        or old.get("subject") != req["subject"]
        or old.get("visual_index") != req["visual_index"]
        or req.get("sources") != old.get("sources")
        or req.get("items") != old.get("items")
    ):
        return None
    report = old["report"]
    graph = report.get("dependencies")
    if not graph or not req.get("check_dialogue"):
        return None
    validate_report(old, report)
    size = len(req["sections"])
    graph_ok(graph, size)
    if [q["unit"] for q in req.get("questions", [])] != [
        q["unit"] for q in old.get("questions", [])
    ]:
        return None
    if any(not c["sections"] for c in report["coverage"].values()):
        return None
    narrow = (
        caption_scope(req, old, graph, size)
        or location_scope(req, old, graph, size)
        or feedback_scope(req, old, graph, size)
    )
    if narrow:
        return narrow
    changed = set().union(*req["impact"].get("units", {}).values())
    # Partially rejected work can only contribute expressly checked, unaffected
    # units. A bad source, solution, or missing proof obliges a fresh review.
    if report["status"] != "pass":
        if not report.get("findings") or not all(
            f["category"] in {"visual_issues", "other_issues"}
            and f.get("isolated_units")
            for f in report["findings"]
        ):
            return None
        for f in report["findings"]:
            changed.update(f["isolated_units"])
    if not changed and req["impact"]["scope"] != "presentation":
        return None
    # Check the private question anchor/value in addition to visible replies.
    for p, q in zip(old.get("questions", []), req.get("questions", []), strict=True):
        if p != q:
            changed.add(q["unit"])
    edges = [tuple(x) for x in graph["edges"]]
    linked = [c["sections"] for c in report["coverage"].values()]
    linked += [
        [n for n, s in enumerate(req["sections"], 1) if item in s["items"]]
        for item in req["items"]
    ]
    nodes = set(changed)
    while True:
        more = {b for a, b in edges if a in nodes}
        for group in linked:
            if nodes.intersection(group):
                more.update(group)
        if more <= nodes:
            break
        nodes.update(more)
    if nodes.intersection(graph["roots"]) or len(nodes) == size:
        return None
    adjacent = {x + d for x in nodes for d in (-1, 1) if 1 <= x + d <= size}
    adjacent.update(a for a, b in edges if b in nodes)
    touched = [
        i
        for i, e in enumerate(old["inventory"]["entries"], 1)
        if nodes.intersection(report["coverage"][e["label"]]["sections"])
    ]
    return {
        "baseline": old["seal"],
        "changed": sorted(changed),
        "units": sorted(nodes),
        "context": sorted(adjacent - nodes),
        "coverage": touched,
        "retained": sorted(set(range(1, size + 1)) - nodes),
    }
