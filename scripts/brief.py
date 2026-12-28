"""Review only the necessary evidence, without generating a verdict or an answer."""

from copy import deepcopy

import review
from changes import focus, graph_ok
from course import MARK, fingerprint, need, nonempty, parse, save

# Each group is an independent judgement by the referee. Keep one evidence paragraph
# per question instead of re-composing its answer for every matching checklist.
GROUPS = {
    "reasoning": ("boundaries", "answers_and_methods", "subject_reasoning"),
    "teaching": (
        "knowledge_structure",
        "progression",
        "goal_evidence",
        "lectures_and_followups",
        "dialogue_flow",
    ),
    "transfer": ("transfer_application",),
    "presentation": (
        "formulas_and_display",
        "visuals_and_interaction",
        "board_readability",
    ),
    "release": (
        "visibility",
        "topic_tags",
        "equivalence",
        "originality_and_rights",
        "required_credits",
    ),
}


def bind(req):
    return fingerprint([req["request"], req["inventory"], req["revision"]])


def fixed_links(scope):
    return scope and any(
        scope.get(k) for k in ("feedback_only", "locations_only", "caption_only")
    )


def prior_scope(req, history):
    base = history[-1] if history else None
    scope = req.get("focus")
    need(
        base
        and scope
        and scope["baseline"] == base["seal"]
        and scope == focus(req, history),
        "缺少可用的局部审核依据，请做全审",
    )
    need(req["previous"] == base["seal"], "审核历史已更新")
    return base, scope


def adopt(q, referee):
    """New referee explicitly takes responsibility for checking the affected entries."""
    req = parse(q / "pending.json")
    need("inventory" not in req, "已提交清单")
    base, scope = prior_scope(req, review.history(q))
    inv = deepcopy(base["inventory"])
    inv.update(
        request=req["request"],
        reviewer=referee,
        inherited={
            "seal": base["seal"],
            "referee": base["report"]["reviewer"],
            "inventory": fingerprint(base["inventory"]),
        },
    )
    review.validate_inventory(req, inv)
    return inv


def requirements(req, history):
    form = review.form(req)
    mode = "full"
    scope = None
    old = None
    ids = list(range(1, len(req["sections"]) + 1))
    rows = list(range(1, len(req["inventory"]["entries"]) + 1))
    if req["inventory"].get("inherited"):
        base, scope = prior_scope(req, history)
        mode = "local"
        old = base["report"]
        ids, rows = scope["units"], scope["coverage"]
    listed = lambda i: i in ids
    tests = {
        name: list(set(keys).intersection(form["checks"]))
        for name, keys in GROUPS.items()
    }
    active = {name: sorted(x) for name, x in tests.items() if x}
    need(
        set().union(*active.values()) == set(form["checks"]),
        "发现未知审阅要求，使用原生报告",
    )
    if mode == "local":
        # Global claims and the held-out challenge are unchanged, the referee
        # must still explain why the edit does not change the transfer result.
        active.pop("transfer", None)
        if scope.get("locations_only"):
            # The sealed text, all visuals and the answer mappings are identical.
            # Recheck transitions and the actual display, retain prior subject and rights evidence.
            active.pop("reasoning", None)
            active.pop("release", None)
    fields = {
        "binding": bind(req),
        "reviewer": req["inventory"]["reviewer"],
        "status": "",
        "sections": {str(n): "" for n in ids},
        "coverage": {str(n): [] for n in rows},
        "visuals": {
            k: "" for k, v in req["visual_index"].items() if listed(v["section"])
        },
        "questions": {
            str(i): ""
            for i, v in enumerate(req.get("questions", []), 1)
            if listed(v["unit"])
        },
        "checks": dict.fromkeys(active, ""),
        "resolved": dict.fromkeys(req["prior"], ""),
        **(
            {"locator_notes": dict.fromkeys(req["locator_alerts"], "")}
            if req.get("locator_alerts")
            else {}
        ),
        "findings": [],
    }
    if old is not None:
        fields["confirm_scope"] = ""
        if fixed_links(scope):
            fields["coverage"] = {str(n): "" for n in rows}
    return form, fields, active, scope, old


def compact(w, k, task, plan, req, doc):
    """A single, private reading copy. Suppress unmodified units only after explicit adoption."""
    from flow import compact_proof

    q = w / "reviews" / k
    _, out, active, scope, old = requirements(req, review.history(q))
    ids = {int(x) for x in out["sections"]}
    context = set(scope["context"]) if scope else set()
    # Keep complete text for semantic changes. For tightly bound field-only
    # edits, show the join and give the referee a version-bound direct lookup.
    short_context = context if fixed_links(scope) else set()
    alerts = {row["unit"] for row in req.get("locator_alerts", {}).values()}
    full = ids | (context - short_context) | alerts
    units = []
    visible = {}
    ordinal = 0
    indexes = set()
    test_indexes = set()
    visual_no = 0
    for i, s in enumerate(doc["sections"], 1):
        if i in full:
            turns = []
            for t in s["turns"]:
                turns.append(
                    [
                        t.get("start_at")
                        or ("讲" if t["kind"] == "explain" else t["ask"]),
                        t["answer"],
                    ]
                )
            units.append([i, s["body"], turns])
        for v in MARK.findall(s["body"]):
            if i in full:
                visible[v] = doc["visuals"][v]
                test_indexes.add(visual_no)
                if "image" not in doc["visuals"][v]:
                    indexes.add(ordinal)
            if "image" not in doc["visuals"][v]:
                ordinal += 1
            visual_no += 1
    proof = compact_proof(w, k)
    receipt = parse(w / "checks" / k / "check.json")
    proof["checks"] = receipt.get("verified", {}).get("results", [])
    # Never hide a warning on an ostensibly unchanged block.
    if scope:
        proof["browser"]["figures"] = [
            r
            for r in proof["browser"]["figures"]
            if r["frame"] - 1 in indexes or r.get("clipped") or r.get("overflow")
        ]
        proof["tests"] = [
            r
            for i, r in enumerate(proof["tests"])
            if i in test_indexes or r["warnings"]
        ]
        proof["checks"] = [r for r in proof["checks"] if r["unit"] in full]
    data = {
        "title": task["title"],
        "summary": doc["summary"],
        "version": req["revision"],
        "visual_needs": {
            i + 1: e["visual_needs"]
            for i, e in enumerate(req["inventory"]["entries"])
            if e.get("visual_needs") and str(i + 1) in out["coverage"]
        },
        "screens": str(w / "checks" / k / "screens"),
        "disclosure": req["visibility"],
        "scope": scope or "full",
        "structure": [u["title"] for u in req["sections"]],
        "units": units,
        "closing": doc["closing"]["answer"],
        "components": visible,
        "proof": proof,
        "routes": receipt.get("route_check", {}),
        "checks": active,
        "prior": req["prior"],
        "response": req["response"],
        "claims": {n: req["inventory"]["entries"][int(n) - 1] for n in out["coverage"]},
        "item_map": {
            k: [i for i, s in enumerate(req["sections"], 1) if k in s["items"]]
            for k in req["items"]
        },
        "questions": {n: req["questions"][int(n) - 1] for n in out["questions"]},
    }
    if req.get("workshop"):
        a = w / "authoring" / k
        prep = parse(a / "preparation.json")
        notes = parse(a / "deepening.json")
        data["preparation"] = {
            t: prep[t] for t in ("difficulty", "transfer", "outcome")
        }
        data["deepening"] = {
            t: notes[t] for t in ("revision", "first_read", "revision_use", "transfer")
        }
    if scope:
        data["dependencies"] = old["dependencies"]
        data["old_observations"] = {
            str(n): old["sections"][str(n)] for n in sorted(full)
        }
        if short_context:
            data["context_index"] = []
            for n in sorted(short_context - full):
                u = doc["sections"][n - 1]
                data["context_index"].append(
                    [
                        n,
                        u["title"],
                        u["turns"][0]["answer"][:88],
                        u["turns"][-1]["answer"][-100:],
                        old["sections"][str(n)][:126],
                    ]
                )
            data["detail_command"] = (
                "detail W L 段号… 取同版全文、对话、图示及读数。涉及衔接、引用或判断不清时展开。"
            )
        if scope.get("caption_only"):
            data["claim_links"] = {
                n: old["coverage"][item["label"]] for n, item in data["claims"].items()
            }
            data["instructions"] = (
                "仅图注修订。核对新旧图注、原始数据、真实图示、读数、实际讲解及引用处，确认不影响推导。coverage 逐项写依据。发现额外影响须退修全审。"
            )
        if scope.get("feedback_only"):
            baseline = review.history(q)[-1]
            index = scope["changed"][0] - 1
            data["previous_feedback"] = baseline["snapshot"]["units"][index]["quiz"][
                "wrong"
            ]
            data["claim_links"] = {
                n: old["coverage"][item["label"]] for n, item in data["claims"].items()
            }
            data["instructions"] = (
                "仅错选提示变化。逐项选择并复核得分、正确解释、所有错项反馈和关联推理。"
                "coverage 每项填写文字依据，原题与各段映射保持不变。发现额外影响请退修全审。"
            )
        if scope.get("locations_only"):
            previous = review.history(q)[-1]["snapshot"]["units"]
            data["anchor_changes"] = {
                n: {
                    "old": previous[n - 1]["anchors"],
                    "new": req["snapshot"]["units"][n - 1]["anchors"],
                }
                for n in ids
            }
            data["claim_links"] = {
                n: old["coverage"][item["label"]] for n, item in data["claims"].items()
            }
            data["instructions"] = (
                "仅定位有变。对照每轮首句、板书范围、追问依据和同版定位实测。"
                "anchor_changes 依次列出每轮起始小标题与追问引用序号。"
                "coverage 逐项填写文字依据。涉及内容变动或新的遗漏请退修全审。"
            )
    save(q / "brief-form.json", out)
    save(q / "brief.json", data)
    return {
        "packet": str(q / "brief.json"),
        "form": str(q / "brief-form.json"),
        "units": sorted(ids),
        "adjacent": sorted(context),
        "binding": bind(req),
    }


def detail(w, k, req, doc, numbers):
    """Read the live compiled material, never trust stale excerpts from an old packet."""
    need(numbers and len(numbers) == len(set(numbers)), "指定需要展开的不同段号")
    receipt = parse(w / "checks" / k / "check.json")
    data = []
    for n in numbers:
        need(1 <= n <= len(doc["sections"]), "段号超出范围")
        unit = doc["sections"][n - 1]
        data.append(
            {
                "unit": n,
                "body": unit["body"],
                "turns": unit["turns"],
                "components": {
                    v: doc["visuals"][v] for v in MARK.findall(unit["body"])
                },
                "verified": [
                    r
                    for r in receipt.get("verified", {}).get("results", [])
                    if r["unit"] == n
                ],
            }
        )
    return {"binding": bind(req), "sections": data}


def compile_report(req, history, data):
    form, blank, groups, scope, old = requirements(req, history)
    need(
        isinstance(data, dict)
        and set(blank) <= set(data) <= set(blank) | {"dependencies"},
        "核对本轮 brief-form.json 的字段",
    )
    need(
        data["binding"] == bind(req)
        and data["reviewer"] == req["inventory"]["reviewer"],
        "审核材料或审阅者已变更",
    )
    for f in ("coverage", "sections", "visuals", "questions", "checks", "resolved"):
        need(
            isinstance(data[f], dict) and data[f].keys() == blank[f].keys(),
            f + " 的证据范围不符",
        )
    if scope:
        need(
            nonempty(data["confirm_scope"]), "独立核实局部范围、依赖、衔接和验收题影响"
        )
        for field in ("coverage", "sections", "checks", "visuals", "question_value"):
            if field in form:
                form[field] = deepcopy(old[field])
        form["dependencies"] = deepcopy(old["dependencies"])
        need(
            "dependencies" not in data or data["dependencies"] == form["dependencies"],
            "依赖关系改变，请重新整课核对",
        )
        form["scope_evidence"] = data["confirm_scope"]
    elif "dependencies" in data:
        graph_ok(data["dependencies"], len(req["sections"]))
        form["dependencies"] = data["dependencies"]
    form["status"] = data["status"]
    form["findings"] = data["findings"]
    form["resolved"] = data["resolved"]
    if req.get("locator_alerts"):
        form["locator_notes"] = data["locator_notes"]
    form["items"] = {
        k: [i for i, s in enumerate(req["sections"], 1) if k in s["items"]]
        for k in form["items"]
    }
    for field, name in (
        ("sections", "sections"),
        ("visuals", "visuals"),
        ("questions", "question_value"),
    ):
        if data[field]:
            form[name].update(data[field])
    for label, keys in groups.items():
        for field in keys:
            form["checks"][field] = data["checks"][label]
    for i, val in data["coverage"].items():
        entry = req["inventory"]["entries"][int(i) - 1]
        if fixed_links(scope):
            need(nonempty(val), "请逐项说明改动与原解答是否一致")
            form["coverage"][entry["label"]]["evidence"] = val
            continue
        indices = val.get("sections") if isinstance(val, dict) else val
        need(
            isinstance(indices, list)
            and all(type(n) is int and str(n) in data["sections"] for n in indices),
            "重审条目须关联当前核验的段落。跨段影响未覆盖时扩大审阅范围。",
        )
        reason = val.get("evidence") if isinstance(val, dict) else None
        if not reason and indices:
            # Evidence references point at explicit human findings in this report.
            reason = entry["label"] + " → " + ", ".join("§" + str(n) for n in indices)
        form["coverage"][entry["label"]] = {
            "sections": indices,
            "evidence": reason,
            "visuals": val.get("visuals", {}) if isinstance(val, dict) else {},
        }
    review.validate_report(req, form)
    return form


def collection(work, plan, rows):
    """Project completed lesson records for a suite reviewer, never mark the audit passed."""
    from publication import audit_request

    request, _ = audit_request(work, plan, rows)
    table = []
    for task in rows:
        k = task["id"]
        row = review.history(review.folder_for(work, task))[-1]
        outcome = row["report"]["checks"]
        check = parse(work / "checks" / k / "check.json")
        table.append(
            {
                "lesson": k,
                "title": task["title"],
                "target": task.get("goal"),
                "prerequisites": task.get("design", {}).get("prerequisites", []),
                "exercise": task.get("design", {}).get("exercise"),
                "units": [s["title"] for s in row["sections"]],
                "verified": check.get("verified", {}).get("results", []),
                "assets": [d.get("engine") for d in check["visuals"].values()],
                "evidence": list(
                    dict.fromkeys(
                        outcome[t]
                        for t in (
                            "knowledge_structure",
                            "goal_evidence",
                            "originality_and_rights",
                            "required_credits",
                        )
                        if t in outcome
                    )
                ),
                "sha256": check["sha256"],
                "preview": check["preview"],
            }
        )
    save(
        work / "suite-brief.json",
        {"request": request, "title": plan["title"], "lessons": table},
    )
    return {
        "request": request,
        "count": len(table),
        "file": str(work / "suite-brief.json"),
    }
