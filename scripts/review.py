"""Private, version-bound independent review. The host delegates, this module never calls a model."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

from course import MARK, filehash, fingerprint, need, nonempty, parse, save
from teaching import key as identity
from teaching import question_opening

CATEGORIES = (
    "missing_questions",
    "missing_knowledge",
    "wrong_answers",
    "unexplained_sections",
    "visual_issues",
    "publication_issues",
    "other_issues",
)
CHECKS = (
    "boundaries",
    "answers_and_methods",
    "subject_reasoning",
    "lectures_and_followups",
    "formulas_and_display",
    "visuals_and_interaction",
    "visibility",
)
SUBJECTS = ("math", "physics", "chemistry", "biology", "general")
VISUAL_NEEDS = ("interaction", "relation", "chart")


def visual_roles(visual):
    """Reject impossible uses. The reviewer checks what the rendered component actually teaches."""
    engine = visual.get("engine")
    if "image" in visual:
        return ["relation", "chart"]
    if "spec" in visual:
        spec = visual["spec"]
        interactive = spec.get("controls") or spec.get("timeline")
    elif engine == "json-render":
        # Only actual bound controls, cameras or playback qualify. A static OCPlane does not.
        interactive = any(
            obj.get("type") in {"OCWave", "OCSurface", "OCCloud"}
            or (
                isinstance(value := obj.get("props", {}).get("value"), dict)
                and ("$bindState" in value or "$bindItem" in value)
            )
            for obj in visual["payload"]["elements"].values()
        )
    elif engine in ("activity", "parameter"):
        return ["interaction"]
    elif engine == "markmap":
        return ["relation"]
    elif engine == "mermaid":
        source = visual["payload"]
        if isinstance(source, dict):
            source = source.get("source", source.get("code", "flowchart"))
        # Mermaid also supports quantitative diagrams such as pie and XY charts.
        if source.lstrip().startswith(("flowchart", "graph")):
            return ["relation"]
        interactive = False
    elif engine == "functions":
        interactive = any(
            p.get("draggable") for p in visual["payload"].get("geometry", [])
        )
    elif engine == "echarts":
        option = visual["payload"].get("option", visual["payload"])
        option = option.get("baseOption") or option
        interactive = visual.get("chart_checks") or any(
            option.get(k)
            for k in ("timeline", "legend", "brush", "visualMap", "dataZoom")
        )
    else:
        interactive = False
    return list(VISUAL_NEEDS) if interactive else ["relation", "chart"]


def stamp(work, task, plan):
    """Include private annotations, source references, package metadata and real images."""
    from board_first import read

    refs = {}
    draft = read(work, task)
    for k, visual in draft.get("visuals", {}).items():
        if "image" in visual:
            image = (work / visual["image"]).resolve()
            need(image.is_relative_to(work), "图片超出工作区")
            refs[k] = filehash(image)
    header = {k: plan.get(k) for k in ("title", "overview", "packages", "mode")}
    return fingerprint([task, header, draft, refs])


def revision(work, task, plan):
    folder = work / "checks" / task["id"]
    data = parse(folder / "check.json")
    digest = stamp(work, task, plan)
    need(data.get("review_input") == digest, "课稿、来源或资源已修改，请重新送审")
    need(
        filehash(folder / "lesson.ridoc") == data["sha256"]
        and filehash(folder / "preview.html") == data["preview"],
        "样课或预览有变，请重新检查",
    )
    return fingerprint([digest, data])


def folder_for(work, task):
    return work / "reviews" / task["id"]


@contextmanager
def exclusive(folder):
    # A process lock also releases after an interrupted review command.
    import fcntl

    folder.mkdir(exist_ok=True, parents=True)
    with (folder / "review.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def history(folder):
    path = folder / "history.json"
    entries = parse(path) if path.exists() else []
    previous = ""
    for entry in entries:
        need(
            entry["previous"] == previous
            and entry["seal"]
            == fingerprint({k: v for k, v in entry.items() if k != "seal"}),
            "审阅历史有变，请恢复记录",
        )
        previous = entry["seal"]
    return entries


def state(work, task, plan):
    folder = folder_for(work, task)
    if not folder.exists():
        return "unreviewed"
    try:
        entries = history(folder)
        rev = revision(work, task, plan)
        pending = folder / "pending.json"
        if pending.exists():
            req = parse(pending)
            if not entries or req["request"] != entries[-1]["request"]:
                if req["revision"] != rev:
                    return "stale"
                return "awaiting_review" if "inventory" in req else "awaiting_inventory"
        if entries and entries[-1]["revision"] == rev:
            report = entries[-1]["report"]
            validate_report(entries[-1], report)
            return report["status"]
        return "stale" if entries else "unreviewed"
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return "stale"


def require_pass(work, task, plan):
    result = state(work, task, plan)
    need(
        result == "pass",
        f"{task['id']} 内容审阅 {result}，请用 review → inventory → record 完成独立复核",
    )


def prepare(work, task, plan, inv, draft, args):
    folder = folder_for(work, task)
    with exclusive(folder):
        entries = history(folder)
        status = state(work, task, plan)
        rev = revision(work, task, plan)
        need(
            nonempty(args.author) and identity(args.author),
            "请提供真实的写课 Agent 标识",
        )
        need(status != "pass", "该版本已通过审阅")
        if status.startswith("awaiting_"):
            req = parse(folder / "pending.json")
            need(
                args.author == req["author"] and args.subject == req["subject"],
                "已有待审任务，请按原作者和科目续做",
            )
            return {"status": status, "folder": str(folder), "request": req["request"]}
        if entries:
            need(
                nonempty(args.response),
                "请用 --response 说明上次审阅后的修改或核对依据",
            )
        if status == "revise":
            raise ValueError(
                "返修稿未变，请先修改或在课稿内用 review_note 记录原件核对证据"
            )
        prior = {}
        for entry in reversed(entries):
            if entry["report"]["status"] == "pass":
                break
            for i, finding in enumerate(entry["report"]["findings"], 1):
                prior[f"{entry['round']}.{i}"] = finding
        sources = [
            {**s, "path": inv["files"][s["id"]]["path"]} for s in task["sources"]
        ]
        author_ids = sorted({args.author, *(e["author"] for e in entries)})
        req = {
            "lesson": task["id"],
            "round": len(entries) + 1,
            "previous": entries[-1]["seal"] if entries else "",
            "revision": rev,
            "subject": args.subject,
            "author": args.author,
            "authors": author_ids,
            "prior": prior,
            "response": args.response,
            "sources": sources,
            "items": task["items"],
            "sections": [
                {"title": sec["title"], "items": sec["items"]}
                for sec in draft["sections"]
            ],
            "visuals": list(draft.get("visuals", {})),
            "visual_index": {
                key: {"section": i, "roles": visual_roles(draft["visuals"][key])}
                for i, section in enumerate(draft["sections"], 1)
                for key in MARK.findall(section["body"])
            },
            "visibility": task["source_display"],
            "tags": task.get("tags", []),
        }
        if task.get("purpose") == "public":
            req["publication"] = task["publication"]
            req["public_work"] = draft.get("public_work", {})
        if "design" in task:
            design = task["design"]
            req["assignment"] = {
                "learner": design["learner"],
                "target": design["target"],
                "goal": task["goal"],
                "prerequisites": design["prerequisites"],
                "kind": design["kind"],
                "criteria": design["check"],
                "exercise": design["exercise"],
                "origin": design["origin"],
                "problems": [
                    {"question": q["id"], "ref": q["ref"]} for q in design["questions"]
                ],
            }
        if draft.get("_board_first"):
            req["questions"] = draft.get("_question_review", [])
            req["check_structure"] = True
        if draft.get("_dialogue"):
            req["check_dialogue"] = True
            shared = (
                parse(work / "checks" / task["id"] / "check.json")
                .get("route_check", {})
                .get("shared", {})
            )
            if shared:
                req["locator_alerts"] = shared
            req["openings_to_review"] = [
                {"unit": i, "turn": j}
                for i, section in enumerate(draft["sections"], 1)
                for j, turn in enumerate(section["turns"], 1)
                if turn["kind"] == "explain" and question_opening(turn["answer"])
            ]
        if draft.get("_workshop"):
            from workshop import preparation

            req["workshop"] = draft["_workshop"]
            req["challenge"] = preparation(work, task)["transfer"]["challenge"]
        from changes import focus, impact, locality, snapshot

        req["snapshot"] = snapshot(work, task, plan, draft)
        req["impact"] = impact(
            entries[-1].get("snapshot") if entries else None, req["snapshot"]
        )
        req["guard"] = locality(work, task, plan, draft)
        candidate = focus(req, entries)
        if candidate:
            req["focus"] = candidate
        req["request"] = fingerprint(req)
        examples = req.get("assignment", {}).get("problems") or [
            {"ref": 1 if sources else 0}
        ]
        if "publication" in req:
            examples = [
                {"ref": 0, "material": name} for name in req["publication"]["materials"]
            ]
            examples.append({"ref": 0, "material": None})
        # Provide only the scope and originals for the first pass, never pre-populate labels.
        save(
            folder / "sources-only.json",
            {
                "request": req["request"],
                "lesson": task["title"],
                "subject": args.subject,
                "scope": task.get("goal", task["brief"]),
                **({"assignment": req["assignment"]} if "assignment" in req else {}),
                **({"publication": req["publication"]} if "publication" in req else {}),
                "sources": sources,
                "visual_options": VISUAL_NEEDS,
                "inventory_template": {
                    "request": req["request"],
                    "reviewer": "",
                    "read": [
                        {"ref": i, "pages": s.get("pages", []), "boundary": ""}
                        for i, s in enumerate(sources, 1)
                    ],
                    "entries": [
                        {
                            **example,
                            "label": "",
                            "location": "",
                            "expected": "",
                            "visual_needs": [],
                        }
                        for example in examples
                    ],
                },
            },
        )
        save(folder / "pending.json", req)
        return {
            "status": "awaiting_inventory",
            "sources_only": str(folder / "sources-only.json"),
            "round": req["round"],
            "request": req["request"],
        }


def validate_inventory(req, inv):
    need(inv["request"] == req["request"], "清单对应其他审阅任务")
    reviewer = inv["reviewer"]
    need(
        nonempty(reviewer)
        and identity(reviewer)
        and identity(reviewer) not in {identity(a) for a in req["authors"]},
        "须交由独立审阅者核对",
    )
    readings = inv["read"]
    need(
        isinstance(readings, list) and len(readings) == len(req["sources"]),
        "未核对全部原件",
    )
    for i, (src, record) in enumerate(zip(req["sources"], readings), 1):
        need(
            type(record["ref"]) is int
            and record["ref"] == i
            and nonempty(record["boundary"])
            and record["pages"] == src.get("pages", []),
            "请核对实际页码、边界和答案归属",
        )
    labels = set()
    assignment = req.get("assignment", {})
    expected = {p["question"]: p["ref"] for p in assignment.get("problems", [])}
    covered = set()
    materials = set()
    need(
        isinstance(inv["entries"], list) and inv["entries"], "须从原件独立列题或知识点"
    )
    for row in inv["entries"]:
        need(
            all(nonempty(row[k]) for k in ("label", "location", "expected"))
            and type(row["ref"]) is int
            and (
                1 <= row["ref"] <= len(readings)
                or (row["ref"] == 0 and nonempty(assignment.get("exercise")))
            )
            and row["label"] not in labels,
            "清单缺题号、原件位置、独立解答或条目重名",
        )
        labels.add(row["label"])
        if "visual_index" in req:
            needs = row.get("visual_needs", [])
            need(
                isinstance(needs, list)
                and all(n in VISUAL_NEEDS for n in needs)
                and len(set(needs)) == len(needs),
                f"{row['label']} 请逐项填写 visual_needs，可选 interaction、relation、chart，无需时填 []",
            )
        if "publication" in req:
            material = row["material"]
            need(
                material is None or material in req["publication"]["materials"],
                "未知的传播教学条目",
            )
            materials.add(material)
        if "question" in row:
            need(expected.get(row["question"]) == row["ref"], "题目与原件定位不符")
            covered.add(row["question"])
    need(covered == expected.keys(), "原题清单未核全")
    if "publication" in req:
        need(
            materials == {None, *req["publication"]["materials"]},
            "请核对所有替代或授权条目以及自拟验收题",
        )


def form(req):
    return {
        "request": req["request"],
        "reviewer": req["inventory"]["reviewer"],
        "inventory_sha256": fingerprint(req["inventory"]),
        "status": "",
        "coverage": {
            e["label"]: {
                "sections": [],
                "evidence": "",
                **(
                    {"visuals": {n: [] for n in e.get("visual_needs", [])}}
                    if "visual_index" in req
                    else {}
                ),
            }
            for e in req["inventory"]["entries"]
        },
        "items": {i: [] for i in req["items"]},
        "sections": {str(i): "" for i in range(1, len(req["sections"]) + 1)},
        "visuals": {v: "" for v in req["visuals"]},
        **(
            {"question_value": {str(i): "" for i, _ in enumerate(req["questions"], 1)}}
            if req.get("questions")
            else {}
        ),
        "checks": dict.fromkeys(
            CHECKS
            + (("topic_tags",) if req.get("tags") else ())
            + (("knowledge_structure",) if req.get("check_structure") else ())
            + (
                ("board_readability", "dialogue_flow")
                if req.get("check_dialogue")
                else ()
            )
            + (("transfer_application",) if req.get("workshop") else ())
            + (
                ("equivalence", "originality_and_rights", "required_credits")
                if "publication" in req
                else ()
            )
            + (("progression", "goal_evidence") if "assignment" in req else ()),
            "",
        ),
        "resolved": dict.fromkeys(req["prior"], ""),
        **(
            {"locator_notes": dict.fromkeys(req["locator_alerts"], "")}
            if req.get("locator_alerts")
            else {}
        ),
        "findings": [],
    }


def validate_visual_coverage(req, label, row, required):
    links = row.get("visuals", {})
    need(
        isinstance(links, dict)
        and required.keys() <= links.keys() <= set(VISUAL_NEEDS),
        f"{label} 需逐项核对交互、关系图和数据图表",
    )
    for role, keys in links.items():
        if role == "interaction" and isinstance(keys, dict):
            need(
                nonempty(keys.get("reason")) and nonempty(keys.get("fallback")),
                f"{label} 交互例外须说明简化后仍难以实现的原因和替代内容",
            )
            continue
        need(isinstance(keys, list) and keys, f"{label} 缺少 {role}，请退修")
        for key in keys:
            visual = req["visual_index"].get(key) if nonempty(key) else None
            need(
                visual
                and visual["section"] in row["sections"]
                and role in visual["roles"],
                f"{label} 的 {role} 请引用对应板书段内能承担该用途的组件",
            )


def validate_report(req, report):
    template = form(req)
    need(
        isinstance(report, dict)
        and set(template)
        <= set(report)
        <= set(template) | {"dependencies", "scope_evidence"},
        "按本轮 form.json 提交审阅",
    )
    if "dependencies" in report:
        from changes import graph_ok

        graph_ok(report["dependencies"], len(req["sections"]))
    if req["inventory"].get("inherited"):
        need(
            req.get("focus")
            and nonempty(report.get("scope_evidence"))
            and report.get("dependencies"),
            "复用清单须重新核实全部受影响项和依赖",
        )
    else:
        need("scope_evidence" not in report, "未复用的清单须执行完整审核")
    for field in ("request", "reviewer", "inventory_sha256"):
        need(report[field] == template[field], "审阅任务、原始清单或审阅者不一致")
    validate_inventory(req, req["inventory"])
    passed = report["status"] == "pass"
    issues = report["findings"]
    need(
        report["status"] in ("pass", "revise")
        and isinstance(issues, list)
        and bool(issues) != passed,
        "pass 必须无问题，revise 必须给出具体缺项",
    )
    for issue in issues:
        if "patch" in issue:
            from repair import validate_suggestion

            validate_suggestion(issue["patch"])
        if "caption_scope" in issue:
            patch = issue.get("patch", {})
            key = patch.get("visual")
            index = req["visual_index"].get(key)
            need(
                nonempty(issue["caption_scope"])
                and issue["category"] == "visual_issues"
                and patch.get("kind") == "caption"
                and index
                and issue.get("isolated_units") == [index["section"]]
                and (
                    req["snapshot"]["units"][index["section"] - 1].get("caption") or {}
                )
                .get("labels", {})
                .get(key)
                == patch["old"],
                "只为独立、可核对的单个图注标注范围，写出不影响推导的依据",
            )
        if "isolated_units" in issue:
            ids = issue["isolated_units"]
            need(
                isinstance(ids, list)
                and ids
                and all(type(x) is int and 1 <= x <= len(req["sections"]) for x in ids),
                "局部问题需指明段号",
            )
        need(
            issue["category"] in CATEGORIES
            and all(nonempty(issue[f]) for f in ("where", "issue", "fix")),
            "请给出问题分类、位置、依据和修订方式",
        )
    fields = ["coverage", "items", "sections", "visuals", "checks", "resolved"]
    if req.get("locator_alerts"):
        fields.append("locator_notes")
    if req.get("questions"):
        fields.append("question_value")
    for field in fields:
        rows = report[field]
        need(
            isinstance(rows, dict) and rows.keys() == template[field].keys(),
            f"{field} 审阅缺项或多项",
        )
        for k, evidence in rows.items():
            if field in ("coverage", "items"):
                indices = evidence["sections"] if field == "coverage" else evidence
                need(
                    isinstance(indices, list)
                    and (indices or not passed)
                    and all(
                        type(i) is int and 1 <= i <= len(req["sections"])
                        for i in indices
                    )
                    and len(indices) == len(set(indices)),
                    f"{field} {k} 请核对实际板书段号",
                )
                if field == "items":
                    expected = {
                        i for i, s in enumerate(req["sections"], 1) if k in s["items"]
                    }
                    need(
                        not passed or set(indices) == expected,
                        f"{k} 与课稿板书和主讲映射不符",
                    )
                    continue
                # Keep existing approvals readable. A missing visual must still be reportable on revise.
                if passed and "visual_index" in req:
                    validate_visual_coverage(
                        req, k, evidence, template["coverage"][k]["visuals"]
                    )
                if passed and "publication" in req:
                    entry = next(
                        e for e in req["inventory"]["entries"] if e["label"] == k
                    )
                    material = entry["material"]
                    if material:
                        need(
                            any(
                                material in req["sections"][i - 1]["items"]
                                for i in indices
                            ),
                            f"{material} 审阅证据须指向替代材料所在的板书",
                        )
                evidence = evidence["evidence"]
            need(nonempty(evidence), f"{field} {k} 缺实际核对结果")


def submit(work, task, plan, args):
    folder = folder_for(work, task)
    data = parse(args.file)
    with exclusive(folder):
        entries = history(folder)
        need((folder / "pending.json").is_file(), "请先用 review 生成待审任务")
        req = parse(folder / "pending.json")
        need(
            req["request"]
            == fingerprint(
                {k: v for k, v in req.items() if k not in ("request", "inventory")}
            )
            and req["revision"] == revision(work, task, plan)
            and req["previous"] == (entries[-1]["seal"] if entries else ""),
            "任务已变更或已提交，请先运行 status",
        )
        if args.cmd == "inventory":
            need("inventory" not in req, "原件清单已提交，后续发现遗漏请记录在返修项中")
            validate_inventory(req, data)
            if "inherited" in data:
                from brief import adopt

                need(
                    data == adopt(folder, data["reviewer"]), "复用记录与签核清单不一致"
                )
            req["inventory"] = data
            from changes import suggestions

            template = form(req)
            # Section numbers are derivable from the authored item mapping.
            template["items"] = {
                k: [
                    i
                    for i, section in enumerate(req["sections"], 1)
                    if k in section["items"]
                ]
                for k in template["items"]
            }
            save(folder / "form.json", template)
            save(
                folder / "reuse.json",
                {
                    "request": req["request"],
                    "evidence": suggestions(req, entries, template),
                },
            )
            save(folder / "pending.json", req)
            return {
                "status": "awaiting_review",
                "form": str(folder / "form.json"),
                "pending": str(folder / "pending.json"),
                "preview": str(work / "checks" / task["id"] / "preview.html"),
            }
        need("inventory" in req, "请先独立核读原件并提交 inventory")
        validate_report(req, data)
        if req["inventory"].get("inherited"):
            from brief import prior_scope

            base, area = prior_scope(req, entries)
            previous = base["report"]
            need(
                previous["dependencies"] == data["dependencies"], "影响关系变化需要全审"
            )
            if area.get("locations_only"):
                from brief import GROUPS

                stable = (*GROUPS["reasoning"], *GROUPS["release"])
                need(
                    all(
                        previous["checks"].get(k) == data["checks"].get(k)
                        for k in stable
                    ),
                    "仅移动定位时，原题推导和传播记录不可改写。若有冲突须重新全审",
                )
            if (
                area.get("feedback_only")
                or area.get("locations_only")
                or area.get("caption_only")
            ):
                for label, record in previous["coverage"].items():
                    current = data["coverage"][label]
                    need(
                        all(
                            current.get(k) == record.get(k)
                            for k in ("sections", "visuals")
                        ),
                        "仅定位或错项反馈复审不得改动题目与板书、图示的对应关系",
                    )
            for name in ("coverage", "sections", "visuals", "question_value"):
                locked = {
                    "coverage": {
                        e["label"]
                        for i, e in enumerate(base["inventory"]["entries"], 1)
                        if i not in area["coverage"]
                    },
                    "sections": set(map(str, area["retained"])),
                    "visuals": {
                        v
                        for v, e in req["visual_index"].items()
                        if e["section"] in area["retained"]
                    },
                    "question_value": {
                        str(i)
                        for i, e in enumerate(req.get("questions", []), 1)
                        if e["unit"] in area["retained"]
                    },
                }[name]
                need(
                    all(data[name][s] == previous[name][s] for s in locked),
                    "未涉及部分不可改写，需扩大范围",
                )
        entry = {
            **req,
            "report": data,
            "recorded": datetime.now(timezone.utc).isoformat(),
        }
        entry["seal"] = fingerprint(entry)
        save(folder / "history.json", [*entries, entry])
        (folder / "pending.json").unlink(missing_ok=True)
        return {
            "status": data["status"],
            "round": req["round"],
            "findings": data["findings"],
            "history": str(folder / "history.json"),
        }
