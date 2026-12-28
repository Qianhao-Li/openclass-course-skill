"""Translate the agent's source review and the user's decisions into auditable lesson tasks."""

from __future__ import annotations

import re
from collections import defaultdict

from citations import question
from course import (
    ID,
    PURPOSES,
    PURPOSE_QUESTION,
    fingerprint,
    labels,
    need,
    nonempty,
    parse,
    save,
    verify,
)
from teaching import STYLE
from lesson_tags import tag_lesson

MODES = {"separate", "integrate", "primary", "goal", "problems", "custom", "paired", "single"}
ROLES = {"main", "practice", "answer", "supplement"}


def pending(work, kind, message, **details):
    result = {"status": kind, "message": message, **details}
    save(work / "planning.json", result)
    return result


def match_key(title):
    title = re.sub(
        r"^(?:第[一二三四五六七八九十百零〇两\d]+[章节讲课]|\d+(?:\.\d+)*|(?:lesson|chapter|unit)\s*\d+)[\s.、：:-]*",
        "",
        title,
        flags=re.I,
    )
    return re.sub(r"[\W_]+", "", title.casefold())


def check_ref(sid, unit, src):
    need(nonempty(unit.get("title")) and nonempty(unit.get("loc")), sid + " 缺原件定位或标题")
    if "pages" in src:
        ps = unit.get("pages")
        need(
            isinstance(ps, list)
            and ps
            and len(set(ps)) == len(ps)
            and all(type(i) is int and 1 <= i <= src["pages"] for i in ps),
            sid + " 页码无效",
        )
    if src.get("kind") == "project":
        need(unit.get("file") in src["members"], sid + " 课次应绑定项目清单中的实际文件")


def evidence(item, src):
    sid = item["id"].split(".")[0]
    loc = item["loc"]
    if item.get("file") and item["file"] not in loc:
        loc = item["file"] + " · " + loc
    if src.get("revision"):
        loc += f" @ {src['revision']}"
    return {"id": sid, "loc": loc, **({"pages": item["pages"]} if "pages" in item else {})}


def planning_hash(work):
    parts = [parse(work / k) for k in ("structure.json", "intent.json")]
    if parts[1].get("mode") == "problems":
        parts.extend(parse(work / k) for k in ("problems.json", "candidates.json"))
    return fingerprint(parts)


def arrange(work, inventory):
    """No paid calls. Resolve only explicit directions or structurally unambiguous defaults."""
    structure = parse(work / "structure.json")
    sources = inventory["files"]
    need(
        structure["batch"] == inventory["batch"] and structure["sources"].keys() == sources.keys(),
        "请重新分析同批原件",
    )
    for sid, s in sources.items():
        need(structure["sources"][sid]["sha256"] == s["sha256"], "资料版本与结构不一致")
        verify(s)
    path = work / "intent.json"
    if not path.exists():
        save(path, {"brief": inventory.get("brief", ""), "roles": {}, "source_display": None})
    decision = parse(path)
    purpose = decision.get("purpose", inventory.get("purpose"))
    if purpose not in PURPOSES:
        return pending(work, "ask_user", PURPOSE_QUESTION, questions=[PURPOSE_QUESTION])
    decision["purpose"] = purpose
    public = purpose == "public"
    brief = decision.get("brief")
    declared = decision.get("roles", {})
    need(
        isinstance(declared, dict)
        and declared.keys() <= sources.keys()
        and set(declared.values()) <= ROLES,
        "请核对资料 ID 和用途",
    )
    roles = {sid: declared.get(sid, "main") for sid in sources}
    mains = [sid for sid, role in roles.items() if role == "main"]
    mode = decision.get("mode")
    if inventory.get("design_mode"):
        need(mode == inventory["design_mode"], "请保留 discover 时选择的模式，切换模式时使用新批次")
    questions = decision.get("questions", [])
    need(
        isinstance(questions, list) and all(nonempty(q) for q in questions),
        "questions 应为具体问题数组",
    )
    questions = questions.copy()
    if not nonempty(brief):
        questions.append("希望谁通过这些资料学会什么？需要整套课程，还是只学指定部分？")
    if mode is None:
        if len(mains) > 1 and not decision.get("questions"):
            questions.append("这些资料要分别制作课程、融合为一套，还是以其中一份为主、其他作补充？")
        mode = "single" if len(sources) == 1 else "paired"
    need(mode in MODES, "Unknown planning mode")
    display = decision.get("source_display")
    if mode == "goal" and not sources and not display:
        display = {"mode": "none"}
        decision["source_display"] = display
    prompt = question(display, sources)
    if prompt:
        questions.append(prompt)
    if questions:
        return pending(
            work,
            "ask_user",
            "请在对话中确认以下选择，收到明确答复后继续。",
            questions=list(dict.fromkeys(questions)),
            materials={k: sources[k]["title"] for k in mains},
        )
    if public:
        decision["mode"] = mode
        if not decision.get("publication", {}).get("audience"):
            return pending(
                work, "design_course", "请按 references/publication.md 记录传播范围和素材方案。"
            )
        if mode == "problems" or not sources:
            from curriculum import design

            return design(work, inventory, decision, roles)
    elif mode == "problems" or (
        mode == "goal" and ("design" in decision or not sources or inventory.get("design_mode"))
    ):
        from curriculum import design

        return design(work, inventory, decision, roles)
    if not mains or (len(mains) != 1 and mode in {"primary", "single", "paired"}):
        return pending(
            work, "ask_user", "请明确以哪份资料为主，其他资料用于练习、答案核对还是补充？"
        )
    if len(sources) > 1 and mode == "single":
        raise ValueError(
            "Use paired, separate, primary, integrate, goal or custom for multiple sources."
        )
    replacements = decision.get("units", {})
    reviewed = labels(decision.get("reviewed", []), "reviewed")
    need(reviewed <= sources.keys() and replacements.keys() <= sources.keys(), "存在未知资料")
    units = {}
    missing = []
    for sid, info in structure["sources"].items():
        if info["needs_review"] and sid not in reviewed and sid not in replacements:
            missing.append(sid)
            continue
        if sid in replacements:
            rows = [{**v, "id": f"{sid}.u{i}"} for i, v in enumerate(replacements[sid], 1)]
        else:
            rows = [v for v in info["nodes"] if v["teaching"]]
        if not rows:
            missing.append(sid)
            continue
        for row in rows:
            check_ref(sid, row, sources[sid])
            key = row["id"]
            need(
                re.fullmatch(re.escape(sid) + r"\.(?:u)?[1-9]\d*", key) and key not in units,
                "重复或不匹配的单元",
            )
            units[key] = row
    if missing:
        return pending(
            work,
            "review_sources",
            "Agent 请核对原件、项目入口或目录，补全有证据的最末级教学单元。",
            sources=missing,
        )

    def role(key):
        return roles[key.split(".")[0]]

    teaching = [k for k in units if role(k) in {"main", "practice"}]
    if "scope" in decision:
        selected = labels(decision["scope"], "scope")
        need(
            selected and selected <= set(teaching) and nonempty(decision.get("scope_reason")),
            "限定范围时请列明用户指定的教学单元和范围依据",
        )
        teaching = [k for k in teaching if k in selected]
    expected = set(teaching)
    need(expected, "没有可教单元")
    if public:
        from curriculum import design

        need(mode != "separate" or len(mains) == 1, "独立公共课程请分别建批、逐套审阅")
        origins = {k: evidence(units[k], sources[k.split(".")[0]]) for k in teaching}
        return design(work, inventory, decision, roles, origins)
    links = decision.get("links", {})
    need(links.keys() <= expected, "关联的主单元不在本轮范围")
    for k, v in links.items():
        need(
            labels(v, "links") <= units.keys()
            and all(role(x) in {"answer", "supplement"} for x in v),
            k + " 关联只用于答案或补充资料",
        )
    route = decision.get("lessons")
    groups = {}
    if not route and mode in {"integrate", "custom", "goal"}:
        return pending(
            work,
            "design_course",
            "Agent 根据目标和知识依赖编排 lessons，为每课列出 units，检查重复与遗漏。",
            units=teaching,
        )
    if not route:
        order = []
        practices = [k for k in teaching if role(k) == "practice"]
        pairs = decision.get("pairs", {})
        need(pairs.keys() <= set(practices), "pairs 用训练单元 ID 指向主讲 ID")
        matched = defaultdict(list)
        unresolved = []
        for k in practices:
            target = pairs.get(k)
            if target is None:
                matches = [
                    j
                    for j in teaching
                    if role(j) == "main"
                    and match_key(units[k]["title"])
                    and match_key(units[k]["title"]) == match_key(units[j]["title"])
                ]
                if len(matches) != 1:
                    unresolved.append(k)
                    continue
                target = matches[0]
            need(target in expected and role(target) == "main", "无效的讲练关联")
            matched[target].append(k)
        if unresolved:
            return pending(
                work,
                "review_sources",
                "Agent 请据题号或章节核对训练对应关系，用 pairs 或显式 lessons 编排。",
                units=unresolved,
            )
        for k in teaching:
            if role(k) == "main":
                for unit in [k, *matched[k]]:
                    order.append({"units": [unit], "package": k.split(".")[0]})
        route = order
    seen = set()
    used_aux = set()
    result = []
    counts = defaultdict(int)
    for step in route:
        keys = step["units"]
        ids = labels(keys, "units")
        need(ids and ids <= units.keys(), "课程引用未知资料单元")
        core = [k for k in keys if role(k) in {"main", "practice"}]
        need(core and set(core) <= expected, "课程缺教学单元或超出用户选定范围")
        need(
            not (seen & set(core)),
            f"同一教学单元重复分课 {seen & set(core)}。细分请先修订 units，复习引用用 also。",
        )
        if mode in {"separate", "single", "paired", "primary"}:
            need(len(core) == 1, "原目录模式每个最末级教学单元单独成课")
        seen.update(core)
        sid = core[0].split(".")[0]
        origin = units[core[0]]
        package = step.get("package", sid)
        if mode == "separate":
            need(
                package in mains and (role(core[0]) == "practice" or package == sid),
                "分别制课不能混合不同主教材",
            )
            groups[package] = decision.get("titles", {}).get(
                package, "课程 " + str(mains.index(package) + 1)
            )
            need(nonempty(groups[package]), "缺少分包标题")
        else:
            package = "all"
        extra = step.get("also", [])
        need(
            labels(extra, "also") <= units.keys()
            and all(k in expected or role(k) in {"answer", "supplement"} for k in extra),
            "补充引用不在范围内",
        )
        refs = list(dict.fromkeys([*keys, *extra, *[v for k in core for v in links.get(k, [])]]))
        if mode == "separate":
            need(
                all(role(k) != "main" or k.split(".")[0] == package for k in refs),
                "独立课包混入其他主教材",
            )
        used_aux.update(k for k in refs if role(k) in {"answer", "supplement"})
        counts[package] += 1
        title = step.get("title") or origin["title"] + (
            " · 练习" if role(core[0]) == "practice" else ""
        )
        need(nonempty(title), "课名不能为空")
        items = step.get("items") or list(
            dict.fromkeys(it for k in core for it in units[k].get("items", [units[k]["title"]]))
        )
        need(labels(items, "items"), "请从原件列明知识点和题号")
        uid = step.get("id") or "lesson-" + fingerprint(core)[:12]
        need(ID.fullmatch(uid), "Invalid lesson id")
        number = step.get("number")
        if number is not None:
            need(
                isinstance(number, str) and re.fullmatch(r"\d+(?:\.\d+)*", number),
                "课号应按章节提供",
            )
        chapter = step.get("chapter")
        if chapter is not None:
            need(nonempty(chapter) and "\n" not in chapter, "请填写可见章节名")
            from citations import review_text

            if display["mode"] != "all":
                review_text(chapter)
        result.append(
            {
                "id": uid,
                "title": f"{number} {title}" if number else f"{counts[package]:02d} {title}",
                **({"chapter": chapter} if chapter else {}),
                "package": package,
                "units": core,
                "sources": [evidence(units[k], sources[k.split(".")[0]]) for k in refs],
                "items": items,
                **({"goal": step["goal"]} if step.get("goal") else {}),
            }
        )
        tag_lesson(result[-1], step.get("tags", origin.get("tags")))
    need(not expected - seen, "尚未安排的教学单元 " + str(sorted(expected - seen)))
    need(len({x["id"].casefold() for x in result}) == len(result), "重复课次 ID")
    unused = [k for k in units if role(k) in {"answer", "supplement"} and k not in used_aux]
    if unused and not nonempty(decision.get("unused_reason")):
        return pending(
            work,
            "review_sources",
            "Agent 请关联适用的答案和补充材料，或记录未用范围及理由。",
            units=unused,
        )
    fallback_title = "课程合集" if len(mains) > 1 else "课程"
    if len(result) == 1:
        fallback_title = re.sub(r"^\d+\s+", "", result[0]["title"])
    title = decision.get("title") or fallback_title
    for rule in display.get("rules", []):
        need(set(rule.get("lessons", [])) <= {x["id"] for x in result}, "出处范围含未知课次")
    plan = {
        "purpose": purpose,
        "title": title,
        "teaching_style": STYLE,
        "source_display": display,
        "brief": brief,
        "overview": decision.get("overview", ""),
        "mode": mode,
        "packages": groups,
        "lessons": result,
        "planning_hash": planning_hash(work),
    }
    # Preserve the mapping independently of the original files and the lesson drafts.
    save(
        work / "course-map.json",
        {
            "purpose": purpose,
            "mode": mode,
            "source_display": display,
            "packages": groups,
            "scope_reason": decision.get("scope_reason", ""),
            "lessons": [
                {
                    "id": r["id"],
                    "package": r["package"],
                    "title": r["title"],
                    "tags": r["tags"],
                    **({"chapter": r["chapter"]} if "chapter" in r else {}),
                    "units": r["units"],
                    "source_paths": [units[k].get("path", [units[k]["title"]]) for k in r["units"]],
                    "sources": r["sources"],
                    "items": r["items"],
                }
                for r in result
            ],
        },
    )
    save(work / "plan.json", plan)
    info = {
        "purpose": purpose,
        "status": "ready",
        "teaching_style": STYLE,
        "source_display": display,
        "mode": mode,
        "plan": fingerprint(plan),
        "lessons": len(result),
        "packages": dict(counts),
        "coverage": teaching,
        "unused_support": unused,
        "excluded": [k for k in units if role(k) in {"main", "practice"} and k not in expected],
    }
    save(work / "planning.json", info)
    return info


def guard(work, plan):
    if not (work / "structure.json").exists() and "planning_hash" not in plan:
        return
    state = parse(work / "planning.json")
    need(
        state.get("status") == "ready"
        and state.get("plan") == fingerprint(plan)
        and plan.get("planning_hash") == planning_hash(work),
        "意图、范围或结构有变，请按最新要求重新 arrange 后再制课。",
    )
