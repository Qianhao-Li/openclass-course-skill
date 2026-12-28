"""Small, reviewer-proposed corrections. An edit never signs or approves a lesson."""

import os
import tempfile
from copy import deepcopy

import review
from board_first import read
from course import need, nonempty, parse, save, validate
from teaching import compile_draft, normalized


def _fields(patch):
    return {
        "locate": {"lecture", "title"},
        "caption": {"visual", "old", "new"},
        "lecture": {"lecture", "old", "new"},
        "board": {"unit", "old", "new"},
    }.get(patch.get("kind"))


def validate_suggestion(edit):
    need(
        isinstance(edit, dict) and isinstance(edit.get("kind"), str), "修订须指定 kind"
    )
    fields = _fields(edit)
    need(fields and set(edit) == fields | {"kind"}, "请仅填写对应修订的字段")
    for key in fields:
        v = edit[key]
        if key in ("lecture", "unit"):
            need(type(v) is int and v > 0, "段号与主讲序号从 1 开始")
        else:
            need(nonempty(v), f"{key} 请填原文")
    if "old" in fields:
        need(edit["old"] != edit["new"], "修订内容没有变化")


def _bundle(w, task, plan):
    q = review.folder_for(w, task)
    entries = review.history(q)
    need(
        entries and entries[-1]["report"]["status"] == "revise",
        "需要最近的独立退修记录",
    )
    prev = entries[-1]
    need(
        not (q / "pending.json").exists()
        and prev["revision"] == review.revision(w, task, plan),
        "已有待审版本或原稿已改变，不能套用旧建议",
    )
    need(prev.get("check_dialogue"), "旧课稿请走常规返修")
    review.validate_report(prev, prev["report"])
    return q, prev


def ticket(w, task, plan):
    q, prev = _bundle(w, task, plan)
    issues = prev["report"]["findings"]
    data = {
        "baseline": prev["seal"],
        "edits": [f.get("patch") for f in issues],
        "confirmed": False,
        "response": "",
    }
    save(q / "repair-form.json", data)
    return {
        "form": str(q / "repair-form.json"),
        "baseline": prev["seal"],
        "issues": issues,
        "requires_author": [i + 1 for i, e in enumerate(data["edits"]) if e is None],
        "next": "核对修订与追问依据，另存确认表后 repair --apply。需要教材、题设、证据或大幅改动时按常规返修。",
    }


def _once(text, edit):
    old, new = edit["old"], edit["new"]
    need(text.count(old) == 1, "旧内容须在指定范围内唯一匹配")
    return text.replace(old, new, 1)


def _edit(data, guide, script, meta):
    fields = {"baseline", "edits", "confirmed", "response"}
    need(
        isinstance(data, dict)
        and set(data) == fields
        and data["confirmed"] is True
        and nonempty(data["response"]),
        "须明确核对修改、受影响的讲解和追问",
    )
    edits = data["edits"]
    need(isinstance(edits, list) and 1 <= len(edits) <= 100, "请给出本轮的定点修订")
    units, lectures = guide["units"], script["lectures"]
    touched = set()
    for e in edits:
        validate_suggestion(e)
        kind = e["kind"]
        if kind in ("locate", "lecture"):
            i = e["lecture"] - 1
            need(i < len(lectures), "主讲序号超出范围")
            row = lectures[i]
            n = row["unit"]
            if kind == "locate":
                need(
                    i > 0
                    and lectures[i - 1]["unit"] == n
                    and row.get("start_at") != e["title"],
                    "只能改变同段续讲的起点",
                )
                row["start_at"] = e["title"]
            else:
                row["text"] = _once(row["text"], e)
        elif kind == "caption":
            key = e["visual"]
            spec = meta.get("visuals", {}).get(key)
            need(
                spec
                and "description" in spec
                and "image" not in spec
                and "spec" not in spec,
                "只支持结构化组件的 description",
            )
            owners = [u["unit"] for u in units if key in u.get("visuals", [])]
            need(
                len(owners) == 1 and spec["description"] == e["old"],
                "先核对原图注全文和图位",
            )
            n = owners[0]
            spec["description"] = e["new"]
        else:
            n = e["unit"]
            need(n <= len(units), "板书段号超出范围")
            u = units[n - 1]
            u["body"] = _once(u["body"], e)
        touched.add(n)
    return sorted(touched)


def _rollback(saved):
    for path, raw in saved.items():
        if raw is None:
            path.unlink(missing_ok=True)
        elif not path.exists() or path.read_bytes() != raw:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                f.write(raw)
            os.replace(f.name, path)


def apply(w, task, plan, data):
    from flow import invoke

    k = task["id"]
    q, prev = _bundle(w, task, plan)
    need(
        isinstance(data, dict) and data.get("baseline") == prev["seal"],
        "修订依据已过期",
    )
    paths = [
        w / folder / (k + ext)
        for folder, ext in [
            ("boards", ".md"),
            ("boards", ".json"),
            ("guides", ".json"),
            ("guides", ".html"),
            ("lessons", ".json"),
            ("questions", ".json"),
        ]
    ]
    need(
        all(p.resolve().is_relative_to(w) and not p.is_symlink() for p in paths),
        "修订路径异常",
    )
    md, aux, g, html, lesson, qs = paths
    old = read(w, task)
    guide = parse(g)
    original = deepcopy(guide["units"])
    script = parse(lesson)
    meta = parse(aux) if aux.exists() else {}
    affected = _edit(data, guide, script, meta)
    kinds = {e["kind"] for e in data["edits"]}
    positions = [
        (m["unit"], m["start_at"]) for m in script["lectures"] if "start_at" in m
    ]
    saved = {p: p.read_bytes() if p.is_file() else None for p in paths}
    try:
        if "board" in kinds:
            revised = "\n".join(u["body"] for u in guide["units"])
            with tempfile.NamedTemporaryFile(
                "w", dir=md.parent, encoding="utf-8", delete=False
            ) as f:
                f.write(revised + "\n")
            os.replace(f.name, md)
        if "caption" in kinds:
            save(aux, meta)
        if kinds.intersection({"board", "caption", "locate"}):
            target = invoke("guide", w, k)
            after = parse(g)

            def structure(units):
                return [
                    [u.get(x) for x in ("unit", "title", "path", "visuals")]
                    for u in units
                ]

            need(
                structure(after["units"]) == structure(original),
                "标题、段序或组件变化须按完整流程改稿",
            )
            cursor = {}
            for n, loc in positions:
                titles = target.get("start_at_choices", {}).get(str(n), [])
                need(
                    loc in titles and titles.index(loc) > cursor.get(n, -1),
                    "续讲定位须对应唯一且有序的子标题",
                )
                cursor[n] = titles.index(loc)
            script["guide_sha256"] = target["guide_sha256"]
        save(lesson, script)
        result = invoke("listen", w, k)
        if qs.exists():
            questions = parse(qs)
            need(
                questions["lecture_sha256"] == old["_lecture_sha256"], "原追问版本不符"
            )
            questions["lecture_sha256"] = result["lecture_sha256"]
            save(qs, questions)
        new = read(w, task)
        compiled = compile_draft(new, task)
        validate(compiled, task)
        need(old["_lecture_sha256"] != new["_lecture_sha256"], "修改没有生效")
        # Preserve the specific utterance a follow-up referred to, even if the
        # same wording also occurs in another turn.
        if qs.exists():
            for a in questions["questions"]:

                def matches(draft):
                    return [
                        i
                        for i, r in enumerate(draft["lectures"])
                        if r["unit"] == a["unit"]
                        and normalized(a["basis"]) in normalized(r["text"])
                    ]

                need(
                    matches(old) and matches(old) == matches(new),
                    "追问依据改变，请独立重读主讲后再提出追问",
                )
        need(
            review.history(q)[-1]["seal"] == prev["seal"]
            and not (q / "pending.json").exists(),
            "审阅记录在修订中改变",
        )
    except BaseException:
        _rollback(saved)
        raise
    return {
        "updated": affected,
        "types": sorted(kinds),
        "lecture_sha256": new["_lecture_sha256"],
        "next": "submit",
        "response": data["response"],
        "checks": len(new.get("_verified", {}).get("results", [])),
    }
