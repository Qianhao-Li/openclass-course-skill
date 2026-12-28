"""Public courses. The host creates the new teaching material and reviews its meaning.
These checks bind each decision to observable lesson content and a reviewed version.
"""

from __future__ import annotations

import re

from citations import safe
from course import ID, MARK, fingerprint, labels, need, nonempty, parse, save
from problems import NUMBER
from teaching import key, normalized

KINDS = ("explanation", "example", "exercise", "visual", "experiment", "code")
AUDIT = ("coverage", "sequence_and_examples", "reuse_and_credits", "assets_and_exports")


def problem_origins(bank, files, reference):
    origins = {}
    for qid, row in bank.items():
        if row.get("use") == "exclude":
            need(
                row.get("exclusion") in ("false_positive", "out_of_scope"),
                f"{qid} 仅可排除误识别或约定范围外的题目，受限题请设计替代练习",
            )
            continue
        if row.get("use") in ("defer", "duplicate"):
            continue
        ref = reference({**row, "id": row["source"]}, files)
        parts = row.get("parts") or [None]
        for i, part in enumerate(parts, 1):
            name = qid if part is None else f"{qid}:{i}"
            origins[name] = {
                **ref,
                "loc": ref["loc"] + (" · " + part if part else ""),
                "prompt": NUMBER.sub("", row["prompt"], count=1).strip(),
            }
    return origins


def plan_materials(decision, files, origins):
    """Cover every selected unit or question part, including many-to-many mappings."""
    pub = decision["publication"]
    inputs = pub.get("inputs", {})
    need(
        isinstance(inputs, dict)
        and inputs.keys() == files.keys()
        and all(nonempty(basis) for basis in inputs.values()),
        "请逐份记录允许当前 AI 处理资料的依据，受限材料请勿导入",
    )
    need(nonempty(pub.get("audience")), "请记录实际受众和传播范围")
    cards = pub.get("materials", {})
    need(isinstance(cards, dict), "publication.materials 应按教学条目编号填写")
    used, result = set(), {}
    for name, card in cards.items():
        need(ID.fullmatch(name) and isinstance(card, dict), "请使用独立的教学条目 ID")
        selected = labels(card.get("origins"), name)
        need(selected and selected <= origins.keys(), f"{name} 未绑定有效教学单元或小问")
        used.update(selected)
        need(
            card.get("kind") in KINDS and card.get("use") in ("replace", "licensed", "quote"),
            f"{name} 请选择材料类型及 replace、licensed 或 quote",
        )
        need(
            all(nonempty(card.get(k)) for k in ("skill", "difficulty", "check")),
            f"{name} 缺少能力、难度或检验方式",
        )
        if card["use"] != "replace":
            need(nonempty(card.get("basis")), f"{name} 缺适用范围内的授权或必要引用依据")
            safe(card.get("credit"))
        originals = card.get("avoid", [])
        labels(originals, name + " avoid")
        need(not originals or card["use"] == "replace", "仅替代条目使用 avoid")
        refs, originals = [], list(originals)
        for uid in card["origins"]:
            source = origins[uid]
            ref = {k: source[k] for k in ("id", "loc", "pages") if k in source}
            if ref not in refs:
                refs.append(ref)
            if source.get("prompt") and source["prompt"] not in originals:
                originals.append(source["prompt"])
        result[name] = {**card, "refs": refs, "originals": originals}
    need(
        used == origins.keys(),
        f"请为这些原件单元或小问设计等效内容 {sorted(origins.keys() - used)}",
    )
    return result


def coverage_map(cards, lessons):
    """Reverse index kept only in the private planning workspace."""
    missing = set(cards)
    result = {}
    for row in lessons:
        for name in row["items"]:
            if name not in cards:
                continue
            missing.discard(name)
            for origin in cards[name]["origins"]:
                result.setdefault(origin, []).append({"lesson": row["id"], "material": name})
    need(not missing, f"未将替代或授权条目安排到课节 {sorted(missing)}")
    return result


def restricted_text(plan):
    # Private, collected once per command. Do not pass the original questions to the writer.
    return {
        normalized(text)
        for card in plan["publication"]["materials"].values()
        if card["use"] == "replace"
        for text in card["originals"]
        if nonempty(text)
    }


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)


def check_reuse(task, draft, plan, restricted):
    if not restricted:
        return
    fields = [
        task["title"],
        task["goal"],
        task["path"],
        task["design"]["check"],
        plan["title"],
        plan["overview"],
        task["design"]["learner"],
        task["design"]["target"],
        draft["summary"],
        draft["closing"],
        draft.get("model"),
        draft.get("visuals"),
    ]
    for section in draft["sections"]:
        fields.extend((section["body"], section["title"], section["turns"]))
    visible = "\n".join(normalized(text) for text in strings(fields))
    need(
        not any(text in visible for text in restricted),
        "出现整道受限原题或登记的原文，请据能力目标另行创作并验证",
    )


def author_view(task):
    """Give the writer a clean brief. Private source details remain available to the reviewer."""
    if task["purpose"] != "public":
        return task
    pub = task["publication"]
    cards = {
        name: {k: c[k] for k in ("kind", "skill", "difficulty", "check", "use")}
        for name, c in pub["materials"].items()
    }
    return {
        **task,
        "brief": task["design"]["target"],
        "sources": [{"id": s["id"]} for s in task["sources"]],
        "publication": {"audience": pub["audience"], "materials": cards},
    }


def validate_content(task, draft):
    """Require the teaching artifact and its check in the mapped lesson, not a deletion note."""
    cards = task["publication"]["materials"]
    work = draft.get("public_work", {})
    need(
        isinstance(work, dict) and work.keys() == cards.keys(),
        "public_work 应逐项给出成品内容和检验，不能删除原材料后留空",
    )
    sections = draft["sections"]
    need(
        any(normalized(task["design"]["exercise"]) in normalized(s["body"]) for s in sections),
        "请在板书中放入本课自拟的完整练习或验收任务",
    )
    for name, card in cards.items():
        proof = work[name]
        sample, check = proof.get("sample"), proof.get("check")
        need(
            nonempty(sample)
            and nonempty(check)
            and key(sample)
            and key(check)
            and key(sample) != key(check)
            and not MARK.search(sample + check),
            f"{name} 请分别摘录成品和验证内容",
        )
        matched = [s for s in sections if name in s["items"]]
        need(
            any(normalized(sample) in normalized(s["body"]) for s in matched),
            f"{name} 板书未包含登记的教学内容",
        )
        need(
            any(
                normalized(check) in normalized(text)
                for s in matched
                for text in [s["body"], *(t["answer"] for t in s["turns"] if name in t["items"])]
            ),
            f"{name} 对应板书或讲解缺少实际检验",
        )
        if card["kind"] in ("visual", "experiment"):
            vid = proof.get("visual")
            need(
                nonempty(vid) and any(vid in MARK.findall(s["body"]) for s in matched),
                f"{name} 需在对应板书放置实际图示或实验",
            )
            if card["kind"] == "experiment":
                from review import visual_roles

                visual = draft["visuals"][vid]
                need(
                    "image" not in visual
                    and (
                        visual.get("spec", {}).get("controls")
                        or visual.get("spec", {}).get("timeline")
                        or visual.get("engine") in ("parameter", "activity", "functions", "echarts")
                        or (visual.get("engine") == "json-render" and "interaction" in visual_roles(visual))
                    ),
                    f"{name} 缺可操作实验",
                )
        if card["kind"] == "code":
            blocks = (
                m[2]
                for s in matched
                for m in re.finditer(r"(?ms)^(`{3}|~~~)[^\n]*\n(.*?)^\1[ \t]*$", s["body"])
            )
            need(
                any(normalized(sample) in normalized(block) for block in blocks),
                f"{name} 请提供可检验的代码块",
            )


def add_credits(task, rendered):
    """Mandatory attribution follows the material even when optional citations are hidden."""
    for section in rendered["sections"]:
        credits = []
        for item in section["items"]:
            card = task["publication"]["materials"].get(item)
            if card and card["use"] != "replace":
                credits.append(safe(card["credit"]))
        if credits:
            section["body"] += "\n\n" + "\n\n".join(dict.fromkeys(credits))


def audit_request(work, plan, rows):
    import review

    revisions, authors = {}, set()
    for task in rows:
        review.require_pass(work, task, plan)
        entry = review.history(review.folder_for(work, task))[-1]
        revisions[task["id"]] = entry["seal"]
        authors.update(entry["authors"])
    return fingerprint([plan, revisions]), authors


def validate_audit(data, request, authors):
    need(data.get("request") == request, "课表、素材或逐课审阅已变化，请重新审阅整套课程")
    reviewer = data.get("reviewer")
    need(
        nonempty(reviewer) and key(reviewer) and key(reviewer) not in {key(a) for a in authors},
        "整套传播审阅须由未写课的审阅者完成",
    )
    need(
        data.get("status") == "pass" and all(nonempty(data.get(k)) for k in AUDIT),
        "请记录教学覆盖、整体编排、授权署名和可见资源的核对证据，有问题时先返修",
    )


def audit(work, plan, rows, file):
    request, authors = audit_request(work, plan, rows)
    if file is None:
        path = work / "audit-template.json"
        save(path, {"request": request, "reviewer": "", "status": "", **dict.fromkeys(AUDIT, "")})
        return {"status": "awaiting_course_review", "template": str(path)}
    data = parse(file)
    validate_audit(data, request, authors)
    save(work / "audit.json", data)
    return {"status": "pass", "lessons": len(rows)}


def approved(work, plan, rows):
    try:
        data = parse(work / "audit.json")
        validate_audit(data, *audit_request(work, plan, rows))
        return True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
