"""Compile a finite problem set or an observable learning goal into one ordered plan."""

from __future__ import annotations

from collections import defaultdict
from lesson_tags import tag_lesson

import problems
import publication
from citations import review_text
from course import ID, check_text, fingerprint, labels, need, nonempty, save
from planning import check_ref, pending, planning_hash
from teaching import STYLE

KINDS = ("foundation", "method", "practice", "transfer", "assessment")


def required(obj, *keys):
    need(
        isinstance(obj, dict) and all(nonempty(obj.get(k)) for k in keys),
        "请填写 " + ", ".join(keys),
    )


def modules_in_order(modules, final, bank):
    """Respect hard dependencies first, then pedagogical level, coverage and author priority."""
    graph = {}
    for m in modules:
        required(m, "id", "title", "goal", "check")
        need(isinstance(m.get("tags", []), list), "请填写 tags 数组")
        key = m["id"]
        need(ID.fullmatch(key) and key not in graph, "模块编号无效或重复")
        need(
            type(m.get("level", 1)) == int and 1 <= m.get("level", 1) <= 5, "level 应在 1 到 5 之间"
        )
        graph[key] = labels(m.get("requires", []), key)
    inputs = labels(final.get("requires", []), "结课任务")
    need(inputs and inputs <= graph.keys(), "结课任务需指定末端能力")
    for key, deps in graph.items():
        need(deps <= graph.keys() and key not in deps, f"模块 {key} 的先修项未知或自指")
    # Work backwards from the assessment to reject disconnected topics.
    target = set(inputs)
    frontier = list(target)
    while frontier:
        for dep in graph[frontier.pop()] - target:
            target.add(dep)
            frontier.append(dep)
    need(target == graph.keys(), f"存在无法通向结课任务的模块 {sorted(graph.keys() - target)}")
    coverage = defaultdict(set)
    for row in bank.values():
        if row.get("use") in {"exclude", "defer", "duplicate"}:
            continue
        skills = labels(row["skills"], row["id"])
        need(skills <= target, f"{row['id']} 含未定义的知识点 {skills - target}")
        for key in skills:
            coverage[key].add(row["source"])
    left = modules.copy()
    ordered = []
    visited = set()
    while left:
        possible = [m for m in left if graph[m["id"]] <= visited]
        need(possible, f"先修关系存在循环，涉及 {sorted(target - visited)}")
        chosen = min(
            possible,
            key=lambda m: (
                m.get("level", 1),
                -len(coverage[m["id"]]) if m.get("kind") != "foundation" else -len(bank) - 1,
            ),
        )
        ordered.append(chosen)
        visited.add(chosen["id"])
        left.remove(chosen)
    return ordered


def reference(raw, files):
    """Include only checked locators. Never invent a file or page for authored teaching."""
    sid = raw["id"]
    need(sid in files, "引用未知资料 " + str(sid))
    src = files[sid]
    check_ref(sid, {**raw, "title": src["title"]}, src)
    loc = raw["loc"]
    if raw.get("file"):
        loc = raw["file"] + " · " + loc
    return {"id": sid, "loc": loc, **({"pages": raw["pages"]} if "pages" in raw else {})}


def assigned(bank, files, roles):
    grouped = defaultdict(list)
    dup = defaultdict(list)
    for key, row in bank.items():
        use = row.get("use", "auto")
        if use in ("exclude", "defer"):
            continue
        need(nonempty(row.get("prompt")), f"{key} 缺题干")
        ref = reference({**row, "id": row["source"]}, files)
        if use == "duplicate":
            target = row.get("duplicate_of")
            need(
                target in bank and bank[target].get("use") not in ("duplicate", "exclude", "defer"),
                key + " 重复题应指向一份保留讲解的主记录",
            )
            dup[target].append((key, ref))
            continue
        labels(row.get("parts", []), key)
        need(isinstance(row.get("tags", []), list), key + " 的 tags 必须是数组")
        for r in row.get("refs", []):
            need(
                roles.get(r["id"]) in {"answer", "supplement"},
                key + " 的附注应定位至答案或辅助资料",
            )
            reference(r, files)
        main = row["skills"][0]
        if use == "exam":
            main = None
        elif len(row["skills"]) > 1 or use == "transfer":
            need(use in ("auto", "transfer"), key + " 涉及多个模块，请放入综合迁移或结课任务")
            main = ""
        grouped[main].append(row)
    need(grouped, "没有本批可出课的题目，请核对范围或补齐题目")
    for records in grouped.values():
        records.sort(key=lambda r: (r["difficulty"], r["id"]))
    return grouped, dup


def batches(rows, size):
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def design(work, inventory, decision, roles, origins=None):
    mode = decision["mode"]
    public = decision["purpose"] == "public"
    is_bank = mode == "problems" and not public
    files = inventory["files"]
    display = decision["source_display"]
    bank = {}
    if mode == "problems":
        need(files, "题库模式需要题卷或题目清单")
        problems.seed(work, inventory)
        queue = problems.queue(work, inventory)
        if queue["pending"] or queue["sources_to_read"]:
            return pending(
                work, "review_sources", "先分批核读、解题和核对用途，再设计知识模块。", **queue
            )
        bank = problems.load(work, inventory, roles)

    spec = decision.get("design", {})
    if not isinstance(spec, dict) or not all(
        spec.get(k) for k in ("learner", "target", "modules", "final")
    ):
        return pending(
            work,
            "design_course",
            "请由 Agent 补齐起点、目标、先修模块和结课任务，见 references/design.md。",
            problems=len(bank),
        )
    required(spec, "target", "learner")
    required(decision, "title")
    need(
        (not decision.get("scope") or (public and origins)) and not decision.get("lessons"),
        "新模式请用 design 和题单用途限定范围，勿混入旧课表",
    )
    final = spec["final"]
    required(final, "title", "goal", "check")
    modules = modules_in_order(spec["modules"], final, bank)
    materials = {}
    if public:
        if bank:
            assigned(bank, files, roles)  # Check original references privately.
            origins = publication.problem_origins(bank, files, reference)
        materials = publication.plan_materials(decision, files, origins or {})
    if is_bank:
        groups, copies = assigned(bank, files, roles)
    else:
        groups, copies = defaultdict(list), {}
    size = decision.get("practice_size", 3)
    need(type(size) == int and size >= 1, "practice_size 必须为正整数")
    lessons, chapters, done, trace = [], [], {}, {}
    blocked = {k: r["reason"] for k, r in bank.items() if r.get("use") == "defer"}
    excluded = {k: r["reason"] for k, r in bank.items() if r.get("use") == "exclude"}
    for key in [*blocked, *excluded]:
        reference({**bank[key], "id": bank[key]["source"]}, files)
    width = max(2, len(str(len(modules) + 1)))

    def chapter(title):
        check_text(title)
        result = {"number": str(len(chapters) + 1).zfill(width), "title": title, "lessons": []}
        chapters.append(result)
        return result

    def emit(ch, m, step, kind, needs, questions=()):
        title = step["title"]
        goal = step.get("goal", m["goal"])
        check = step.get("check", m["check"])
        challenge = step.get("exercise", "")
        need(kind in KINDS, "未知课型")
        for text in [title, goal, check]:
            check_text(text)
        seq = len(ch["lessons"]) + 1
        num = f"{ch['number']}.{seq:02d}"
        refs = []

        def add_ref(raw):
            ref = reference(raw, files)
            if ref not in refs:
                refs.append(ref)
            return refs.index(ref) + 1

        for ref in step.get("refs", []):
            add_ref(ref)
        extra = step.get("items", [])
        labels(extra, title)
        items = list(extra)
        if public:
            for item in items:
                for ref in materials.get(item, {}).get("refs", []):
                    if ref not in refs:
                        refs.append(ref)
        qdata = []
        for row in questions:
            q = row["id"]
            idx = add_ref({**row, "id": row["source"]})
            item_ids = [q + " · " + label for label in row.get("parts", [])] or [q]
            items.extend(item_ids)
            qdata.append(
                {
                    **row,
                    "ref": idx,
                    "item_ids": item_ids,
                    "support_refs": [add_ref(r) for r in row.get("refs", [])],
                    "duplicates": [
                        {"id": other, "ref": add_ref(src)} for other, src in copies.get(q, [])
                    ],
                }
            )
        need(labels(items, title), title + " 缺学习条目")
        need(nonempty(challenge) or questions, title + " 请先准备一项可独立解答的练习或验收任务")
        if challenge:
            check_text(challenge)
        # A stable, opaque ID keeps private source names out of RIDOC slugs and filenames.
        key = "lesson-" + fingerprint([mode, m["id"], kind, seq])[:14]
        prerequisites = list(dict.fromkeys(needs))
        need(set(prerequisites) <= done.keys(), "先修课必须已编排")
        row = {
            "id": key,
            "title": num + " " + title,
            "package": "all",
            "sources": refs,
            "units": [q["id"] for q in questions],
            "items": items,
            "goal": goal,
            "path": [ch["number"] + " " + ch["title"], num + " " + title],
            "design": {
                "mode": mode,
                "number": num,
                "kind": kind,
                "learner": spec["learner"],
                "target": spec["target"],
                "check": check,
                "exercise": challenge,
                "questions": qdata,
                "requires": prerequisites,
                "prerequisites": [done[i] for i in prerequisites],
                "origin": "questions" if questions else ("supported" if refs else "original"),
            },
        }
        topics = step.get("tags") or m.get("tags") or []
        need(isinstance(topics, list), "标签须为数组")
        tags = topics + [tag for q in questions for tag in q.get("tags", [])]
        tag_lesson(row, tags)
        row["path"][-1] = row["title"]
        need(key not in done, "课号发生冲突")
        done[key] = row["title"]
        lessons.append(row)
        ch["lessons"].append(key)
        for q in qdata:
            mapped = {"lesson": key, "number": num, "kind": kind, "items": q["item_ids"]}
            trace[q["id"]] = mapped
            for a in q["duplicates"]:
                trace[a["id"]] = {**mapped, "duplicate_of": q["id"]}
        return key

    ends = {}
    for m in modules:
        key = m["id"]
        ch = chapter(m["title"])
        parents = [ends[k] for k in m.get("requires", [])]
        if is_bank:
            need("steps" not in m, "题库按题单自动组课，模块无需 steps")
            records = groups[key]
            anchor = [q for q in records if q.get("use") == "example"]
            if not anchor:
                anchor = [q for q in records if q.get("use", "auto") == "auto"][:1]
            need(len(anchor) <= size, key + " 单节例题超过每课容量，请将部分题改为训练")
            others = [q for q in records if q not in anchor]
            kind = m.get("kind", "method")
            need(kind in ("foundation", "method"), "题库模块课型应为 foundation 或 method")
            end = emit(ch, m, m, kind, parents, anchor)
            for i, part in enumerate(batches(others, size), 1):
                step = {
                    "title": m.get("practice_title", m["title"] + " · 变式训练")
                    + (f" {i}" if len(others) > size else "")
                }
                end = emit(ch, m, step, "practice", [end], part)
        else:
            steps = m.get("steps", [m])
            need(isinstance(steps, list) and steps, "每个模块需要一个或多个学习步骤")
            previous = -1
            for i, step in enumerate(steps):
                kind = step.get("kind", "method")
                need(
                    kind in KINDS[:-1] and KINDS.index(kind) >= previous,
                    "请按基础、方法、训练、迁移的顺序组织模块",
                )
                previous = KINDS.index(kind)
                end = emit(ch, m, step, kind, parents if i == 0 else [end])
        ends[key] = end

    last = chapter(final["title"])
    prereqs = [ends[k] for k in final["requires"]]
    for i, part in enumerate(batches(groups[""], size), 1):
        step = {
            "title": final.get("transfer_title", "综合迁移")
            + (f" {i}" if len(groups[""]) > size else "")
        }
        prereqs = [emit(last, {**final, "id": "_finish"}, step, "transfer", prereqs, part)]
    for i, part in enumerate(batches(groups[None], size) or [[]], 1):
        step = {**final}
        if i > 1:
            step["title"] += f" {i}"
            step.pop("exercise", None)
        prereqs = [emit(last, {**final, "id": "_finish"}, step, "assessment", prereqs, part)]

    # Lexical file order must agree with course order, including 100+ lessons.
    rows = {r["id"]: r for r in lessons}
    for ch in chapters:
        size = max(2, len(str(len(ch["lessons"]))))
        for i, lid in enumerate(ch["lessons"], 1):
            row = rows[lid]
            num = ch["number"] + "." + str(i).zfill(size)
            row["design"]["number"] = num
            row["title"] = num + " " + row["title"].split(" ", 1)[1]
            row["path"][-1] = row["title"]
    for row in lessons:
        row["design"]["prerequisites"] = [rows[x]["title"] for x in row["design"]["requires"]]
    if public:
        coverage = publication.coverage_map(materials, lessons)
    else:
        need(
            set(trace).isdisjoint(set(blocked) | set(excluded))
            and set(trace) | set(excluded) | set(blocked) == set(bank),
            "原题清单与课表覆盖不一致",
        )
    for placement in trace.values():
        placement["number"] = rows[placement["lesson"]]["design"]["number"]
    used = {s["id"] for row in lessons for s in row["sources"]}
    unused = files.keys() - used
    if unused and not nonempty(decision.get("unused_reason")):
        return pending(
            work, "review_sources", "请为未使用的资料补定位或说明原因", sources=sorted(unused)
        )
    if "max_lessons" in decision:
        n = decision["max_lessons"]
        need(type(n) == int and n > 0, "max_lessons 应为正整数")
        if len(lessons) > n:
            return pending(
                work,
                "design_course",
                "预计课数超过本批预算，调整编排或与用户协商范围。",
                proposed=len(lessons),
                maximum=n,
            )
    for rule in display.get("rules", []):
        need(set(rule.get("lessons", [])) <= done.keys(), "出处范围含未知课次")
    overview = decision.get("overview") or spec["target"]
    for text in [decision["title"], overview, spec["target"], spec["learner"]]:
        check_text(text)
    if display["mode"] != "all":
        review_text(
            decision["title"],
            overview,
            spec["target"],
            spec["learner"],
            *[ch["title"] for ch in chapters],
        )
        for lesson in lessons:
            review_text(lesson["title"], lesson["goal"], lesson["design"]["check"])
    plan = {
        "purpose": decision["purpose"],
        **({"publication": {**decision["publication"], "materials": materials}} if public else {}),
        "title": decision["title"],
        "teaching_style": STYLE,
        "source_display": display,
        "brief": decision["brief"],
        "overview": overview,
        "mode": mode,
        "packages": {},
        "lessons": lessons,
        "chapters": chapters,
        "unresolved": blocked,
        "planning_hash": planning_hash(work),
    }
    save(work / "plan.json", plan)
    save(
        work / "course-map.json",
        {
            "purpose": decision["purpose"],
            **({"publication": plan["publication"], "coverage": coverage} if public else {}),
            "mode": mode,
            "source_display": display,
            "chapters": chapters,
            "target": spec["target"],
            "learner": spec["learner"],
            "module_order": [m["id"] for m in modules],
            "lessons": lessons,
            "question_index": trace,
            "unresolved": blocked,
            "excluded": excluded,
            "unused_sources": sorted(unused),
            "unused_reason": decision.get("unused_reason", ""),
        },
    )
    return pending(
        work,
        "ready",
        "按已核对的课序逐课写作和审阅",
        plan=fingerprint(plan),
        purpose=decision["purpose"],
        mode=mode,
        teaching_style=STYLE,
        lessons=len(lessons),
        chapters=len(chapters),
        covered=len(coverage) if public else len(trace),
        **(
            {
                "materials": len(materials),
                "replacements": sum(c["use"] == "replace" for c in materials.values()),
            }
            if public
            else {}
        ),
        deferred=list(blocked),
        excluded=list(excluded),
    )
