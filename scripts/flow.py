"""Local orchestration of the existing skill. No paid services, model selection or publishing."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from course import (
    HERE,
    ID,
    filehash,
    fingerprint,
    need,
    parse,
    purpose_gate,
    runtime,
    save,
    tasks,
)
from teaching import DIALOGUE_VERSION, REQUESTS


def invoke(cmd, w, *args):
    res = subprocess.run(
        [sys.executable, "-B", str(HERE / "course.py"), cmd, str(w), *map(str, args)],
        capture_output=True,
        text=True,
        timeout=720,
        check=False,
    )
    need(not res.returncode, (res.stderr or res.stdout)[-1100:])
    return json.loads(res.stdout)


def browser(payload):
    p = subprocess.run(
        ["node", str(HERE / "playback.cjs")],
        cwd=runtime(),
        timeout=150,
        check=False,
        input=json.dumps(payload),
        text=True,
        capture_output=True,
    )
    need(not p.returncode, "请由协调端集中回放，保留课稿。浏览器报告 " + p.stderr[:700])
    return json.loads(p.stdout)


def outline(doc):
    return [[u["unit"], u["title"], u["visuals"]] for u in doc["units"]]


def draft_evidence(w, k):
    """On the coordinator only. Open just the addressed offline draft, never a supplied URL."""
    a = w / "authoring" / k
    if (a / "request-render.json").exists():
        request = parse(a / "request-render.json")
        from board_first import _board
        from workshop import preparation

        _, _, rows = tasks(w)
        current = next(t for t in rows if t["id"] == k)
        # Only native course input is accepted. No queued shell commands or file paths.
        need(
            request
            == {
                "board": _board(w, current)[2],
                "plan": fingerprint(preparation(w, current)),
            },
            "待验任务已变，请重新提交初稿",
        )
        invoke("deepen", w, k)
        (a / "request-render.json").unlink()
    f = a / "draft.html"
    need(f.resolve().is_relative_to(w) and f.is_file(), "先运行 draft")
    stamp = fingerprint([filehash(f), filehash(HERE / "playback.cjs")])
    receipt = a / "observed.json"
    if receipt.exists():
        prev = parse(receipt)
        if prev.get("stamp") == stamp and (a / "start.png").exists():
            return prev
    report = browser({"path": str(f), "shots": str(a), "narrow": True})
    need(
        stamp == fingerprint([filehash(f), filehash(HERE / "playback.cjs")]),
        "初稿已变化",
    )
    data = {"stamp": stamp, **report}
    save(receipt, data)
    return data


def abridge(report):
    """Keep all raw samples on disk. Give the model boundaries, reset status and diagnostics."""
    out = []
    for view in report.get("views", []):
        for i, frame in enumerate(view["frames"], 1):
            warnings = {k: frame[k] for k in ("overflow", "clipped") if frame.get(k)}
            if view["width"] == 1440 or warnings:
                info = {"frame": i, "width": view["width"], **warnings}
                if view["width"] == 1440:
                    info["initial"] = frame["text"][:240]
                for slider in frame.get("sliders", []):
                    samples = slider["samples"]
                    idx = sorted(
                        {0, len(samples) // 2, len(samples) - 1}
                        | {
                            j
                            for j, (x, _) in enumerate(samples)
                            if x in (0, slider["initial"])
                        }
                    )
                    info.setdefault("sliders", []).append(
                        {
                            "label": slider["label"],
                            "n": len(samples),
                            "verified": slider.get("verified", 0),
                            "reset": slider["reset"],
                            "read": [samples[j] for j in idx],
                        }
                    )
                out.append(info)
    return {
        "figures": out,
        "overflow": [v["width"] for v in report.get("views", []) if v["overflow"]],
        **{k: report[k] for k in ("turns", "formulas", "locations") if k in report},
    }


def compact_proof(w, k):
    r = parse(w / "checks" / k / "check.json")
    visuals = []
    for vid, v in r["visuals"].items():
        detail = {"id": vid, "engine": v.get("engine"), "warnings": v.get("notes", [])}
        view = next(iter(v.get("viewports", [])), {})
        if "attempts" in view:
            detail["grading"] = [[t["selected"], t["score"]] for t in view["attempts"]]
        if "chart_checks" in view:
            detail["hover"] = [c["tooltip"] for c in view["chart_checks"]]
        visuals.append(detail)
    return {
        "sha256": r["sha256"],
        "preview": r["preview"],
        "tests": visuals,
        "browser": abridge(r.get("playback", {})),
    }


def packet(w, k, task, plan, short=False, detail_ids=None):
    import board_first
    import review
    from citations import render
    from publication import add_credits
    from teaching import compile_draft

    q = w / "reviews" / k
    need(
        review.state(w, task, plan) == "awaiting_review",
        "先独立列题验算并用 inventory 提交",
    )
    req = parse(q / "pending.json")
    doc = render(task, compile_draft(board_first.read(w, task), task))
    if task["purpose"] == "public":
        add_credits(task, doc)
    if detail_ids is not None:
        from brief import detail

        return detail(w, k, req, doc, detail_ids)
    if short:
        from brief import compact

        return compact(w, k, task, plan, req, doc)
    sections = []
    for i, unit in enumerate(doc["sections"], 1):
        rows = []
        for t in unit["turns"]:
            rows.append(
                {
                    "kind": t["kind"],
                    "answer": t["answer"],
                    "items": t.get("items", []),
                    **({"ask": t["ask"]} if t["kind"] == "followup" else {}),
                    **({"start_at": t["start_at"]} if "start_at" in t else {}),
                }
            )
        sections.append({"n": i, "body": unit["body"], "turns": rows})
    out = {
        "request": req["request"],
        "lesson": task["title"],
        "summary": doc["summary"],
        "units": sections,
        "closing": doc["closing"]["answer"],
        "components": doc.get("visuals", {}),
        "questions": req.get("questions", []),
        "proof": compact_proof(w, k),
        "calculation": doc.get("_verified"),
        "impact": req.get("impact"),
        "prior": req.get("prior"),
        "response": req.get("response"),
        "openings": req.get("openings_to_review", []),
    }
    save(q / "reading.json", out)
    return {
        "document": "reading.json",
        "report": "form.json",
        "impact": out["impact"],
        "evidence": str(w / "checks" / k),
        "question_count": len(out["questions"]),
    }


def script(w, k, task, source):
    """Expand explicitly assigned item indices and supply fixed dialogue cues."""
    guide = parse(w / "guides" / (k + ".json"))
    need(
        guide.get("dialogue") == DIALOGUE_VERSION
        and source.get("guide_sha256") == guide["guide_sha256"],
        "先对照本版 guide 撰写主讲",
    )
    lang = source.setdefault("teaching_language", "zh")
    need(lang in REQUESTS, "使用 zh、en 或 fr")
    first, more, close = REQUESTS[lang]
    result = []
    for i, row in enumerate(source["lectures"]):
        if isinstance(row, list):
            need(len(row) in (3, 4), "依次填写段号、条目、主讲及可选的续讲小标题")
            u, ids, text, *focus = row
            row = {"unit": u, "items": ids, "text": text}
            if focus:
                row["start_at"] = focus[0]
        items = row.get("items", [])
        need(isinstance(items, list), "主讲条目应为数组")
        for x in items:
            need(
                isinstance(x, str) or (type(x) is int and 1 <= x <= len(task["items"])),
                "请核对条目编号",
            )
        row["items"] = [task["items"][x - 1] if type(x) is int else x for x in items]
        row.setdefault("request", first if not i else more)
        result.append(row)
    source["lectures"] = result
    if isinstance(source["closing"], str):
        source["closing"] = {"text": source["closing"]}
    source["closing"].setdefault("request", close)
    return source


def checked_write(path, value, action):
    """Rollback invalid writes without damaging an existing authored file."""
    old = path.read_bytes() if path.is_file() else None
    save(path, value)
    try:
        return action()
    except BaseException:
        if old is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(old)
        raise


def locate(w, task, data):
    """Apply author-selected continuation headings without rewriting any utterance."""
    from board_first import read
    from course import validate
    from teaching import compile_draft

    k = task["id"]
    path = w / "lessons" / (k + ".json")
    qs = w / "questions" / path.name
    need(
        isinstance(data, dict)
        and set(data) <= {"lecture_sha256", "positions", "keep_followups"},
        "定位修订仅接收主讲摘要、positions 和 keep_followups",
    )
    current = read(w, task)
    need(
        data.get("lecture_sha256") == current["_lecture_sha256"],
        "主讲已变化，重新核对定位",
    )
    script_doc = parse(path)
    lectures = script_doc["lectures"]
    edits = data.get("positions")
    need(isinstance(edits, list) and edits, "positions 逐项提供主讲序号及小标题")
    if qs.exists():
        need(data.get("keep_followups") is True, "请核对所有原追问仍适用后显式确认")
    guide = invoke("guide", w, k)
    need(guide["guide_sha256"] == script_doc["guide_sha256"], "板书已变，须先核对主讲")
    changed = set()
    for edit in edits:
        need(
            isinstance(edit, list) and len(edit) == 2, "每行需包含主讲序号和起始小标题"
        )
        index, title = edit
        need(
            type(index) is int and 1 < index <= len(lectures) and index not in changed,
            "主讲序号从 1 起，不能重复或改动首轮",
        )
        previous, row = lectures[index - 2 : index]
        need(previous["unit"] == row["unit"], "仅同段续讲可以重定位")
        need(row.get("start_at") != title, "定位没有变化")
        if title is None:
            row.pop("start_at", None)
        else:
            need(isinstance(title, str) and title.strip(), "小标题应使用原文")
            row["start_at"] = title
        changed.add(index)
    last = {}
    for item in lectures:
        u = str(item["unit"])
        if "start_at" in item:
            options = guide["start_at_choices"].get(u, [])
            name = item["start_at"]
            need(
                name in options and options.index(name) > last.get(u, -1),
                f"第 {u} 段标题需唯一且依次出现，可选 {options}",
            )
            last[u] = options.index(name)

    def apply():
        result = invoke("listen", w, k)

        def recheck():
            validate(compile_draft(read(w, task), task), task)
            return {
                "updated": sorted(changed),
                "lecture_sha256": result["lecture_sha256"],
                "next": "submit",
            }

        if not qs.exists():
            return recheck()
        questions = parse(qs)
        questions["lecture_sha256"] = result["lecture_sha256"]
        return checked_write(qs, questions, recheck)

    return checked_write(path, script_doc, apply)


def execute(args):
    import review
    from publication import author_view

    w = args.work.resolve()
    args.cmd = args.command
    purpose_gate(args)
    _, plan, rows = tasks(w)
    table = {t["id"]: t for t in rows}
    cmd = args.command
    if cmd == "suite":
        from brief import collection

        need(plan.get("purpose") == "public", "整套传播审阅只用于公共课")
        invoke("audit", w)
        return collection(w, plan, rows)
    if cmd == "batch":
        keys = args.ids or list(table)
        need(
            keys and len(set(keys)) == len(keys) and all(k in table for k in keys),
            "请指定不重复的课号",
        )
        browser({"probe": True})

        def verify(key):
            try:
                with review.exclusive(w / "checks" / key):
                    if args.drafts:
                        return {"lesson": key, "read": abridge(draft_evidence(w, key))}
                    invoke("check", w, key, "--isolated")
                    return {"lesson": key, "read": compact_proof(w, key)}
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                return {"lesson": key, "error": str(exc)[:650]}

        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            results = list(pool.map(verify, keys))
        save(w / "playback-report.json", results)
        return {
            "checked": len(results),
            "errors": [r for r in results if "error" in r],
            "file": str(w / "playback-report.json"),
        }
    k = args.lesson
    need(ID.fullmatch(k) and k in table, "未知课号")
    task = table[k]
    a = w / "authoring" / k
    q = w / "reviews" / k
    if cmd == "board":
        return invoke("board", w, k, *([args.file] if args.file else []))
    if cmd == "start":
        if not (a / "preparation.json").exists():
            invoke("prepare", w, k)
        brief = author_view(task)
        board = invoke("board", w, k, "--rules")
        return {
            field: brief[field]
            for field in (
                "title",
                "brief",
                "purpose",
                "source_display",
                "sources",
                "items",
                "goal",
                "design",
                "publication",
            )
            if field in brief
        } | {"board": board}
    if cmd == "draft":
        if not (a / "preparation.json").exists():
            invoke("prepare", w, k)
        if args.defer:
            from board_first import _board
            from workshop import preparation

            _, data, version = _board(w, task)
            if any("spec" in v for v in data.get("visuals", {}).values()):
                save(
                    a / "request-render.json",
                    {"board": version, "plan": fingerprint(preparation(w, task))},
                )
                return {"coordinator": "observe", "lesson": k}
        result = invoke("deepen", w, k)
        (a / "request-render.json").unlink(missing_ok=True)
        info = {
            "outline": outline(parse(a / "draft.json")),
            "record": result["worksheet"],
        }
        if not args.defer:
            info["read"] = abridge(draft_evidence(w, k))
        return info
    if cmd == "observe":
        return abridge(draft_evidence(w, k))
    if cmd == "guide":
        from question_view import inspect_guide
        res = invoke("guide", w, k)
        return {
            **inspect_guide(Path(res["guide"])),
            "guide_sha256": res["guide_sha256"],
            "start_at_choices": res.get("start_at_choices", {}),
            "outline": outline(parse(Path(res["guide"]))),
            "formulas": res["formulas"],
            "workshop": res.get("workshop"),
        }
    if cmd == "locate":
        with review.exclusive(w / "checks" / k):
            return locate(w, task, parse(args.file))
    if cmd == "repair":
        from repair import apply, ticket

        with review.exclusive(w / "checks" / k):
            if args.apply is None:
                return ticket(w, task, plan)
            return apply(w, task, plan, parse(args.apply))
    if cmd == "talk":
        from inline import repair

        value = script(w, k, task, parse(args.file))
        changed = repair(
            [(row, "text") for row in [*value["lectures"], value["closing"]]]
        )
        path = w / "lessons" / (k + ".json")
        result = checked_write(path, value, lambda: invoke("listen", w, k))
        repeated = sorted(
            {
                row["unit"]
                for prev, row in zip(value["lectures"], value["lectures"][1:])
                if prev["unit"] == row["unit"] and not row.get("start_at")
            }
        )
        if repeated:
            result["shared_locations"] = repeated
            result["location_note"] = (
                "续讲仍沿用原定位。若转入新小标题，按 guide 的 start_at_choices 填第四项。"
            )
        if changed:
            result["delimiters"] = changed
        return result
    if cmd == "questions":
        value = parse(args.file)
        need(isinstance(value.get("questions"), list), "缺少 questions")
        need(
            value["lecture_sha256"] == invoke("listen", w, k)["lecture_sha256"],
            "请按新版讲解重新判断追问",
        )
        from inline import repair

        changed = repair(
            [
                (item, field)
                for item in value["questions"]
                for field in ("ask", "answer")
            ]
        )
        from board_first import read
        from course import validate
        from teaching import compile_draft

        def validate_questions():
            d = compile_draft(read(w, task), task)
            validate(d, task)
            return {
                "ready_for_check": k,
                "followups": len(value["questions"]),
                "delimiters": changed,
            }

        return checked_write(w / "questions" / (k + ".json"), value, validate_questions)
    if cmd == "submit":
        history = review.history(q)
        extra = ["--author", args.author, "--subject", args.subject, "--isolated"]
        if history:
            need(
                args.response and args.response.strip(),
                "返修请提供 --response 变更说明",
            )
        if args.response:
            extra += ["--response", args.response]
        with review.exclusive(w / "checks" / k):
            result = invoke("review", w, k, *extra)
        req = parse(q / "pending.json")
        return {
            **result,
            "impact": req.get("impact"),
            "focus": req.get("focus"),
            "locator_alerts": req.get("locator_alerts", {}),
        }
    if cmd == "verify":
        from board_first import read
        from teaching import compile_draft

        path = w / "verification" / (k + ".json")
        if not args.file:
            doc = read(w, task)
            need(doc.get("_verified"), "未登记验算项")
            return doc["_verified"]
        payload = parse(args.file)
        return checked_write(path, payload, lambda: read(w, task)["_verified"])
    if cmd == "focus":
        from brief import adopt

        need(
            review.state(w, task, plan) == "awaiting_inventory", "当前版本不可继承清单"
        )
        inv = adopt(q, args.reviewer)
        if args.preview:
            pending = parse(q / "pending.json")
            prior = review.history(q)[-1]
            return {
                "impact": pending["impact"],
                "focus": pending["focus"],
                "sections": [s["title"] for s in pending["sections"]],
                "dependencies": prior["report"]["dependencies"],
                "claim_ids": pending["focus"]["coverage"],
            }
        with tempfile.TemporaryDirectory(dir=q) as tmp:
            source = Path(tmp) / "carry.json"
            save(source, inv)
            invoke("inventory", w, k, source)
        return packet(w, k, task, plan, True)
    if cmd == "decide":
        from brief import compile_report

        need(review.state(w, task, plan) == "awaiting_review", "当前版本不可签核")
        final = compile_report(
            parse(q / "pending.json"), review.history(q), parse(args.file)
        )
        with tempfile.TemporaryDirectory(dir=q) as tmp:
            file = Path(tmp) / "verdict.json"
            save(file, final)
            return invoke("record", w, k, file)
    if cmd == "inventory":
        inv = parse(args.file)
        blind = parse(q / "sources-only.json")
        need(inv["request"] == blind["request"], "清单与本次任务不一致")
        need(isinstance(inv["entries"], list) and inv["entries"], "请逐项列出核算")
        hard = []
        for item in inv["entries"]:
            needs = item.get("visual_needs", [])
            if needs:
                basis = item.get("visual_basis")
                need(
                    isinstance(basis, str) and basis.strip(),
                    "请核查硬性组件要求。无明确要求或必要操作时 visual_needs 用 []，否则填 visual_basis。",
                )
                hard.append([item["label"], needs, basis])
        pending = parse(q / "pending.json")
        review.validate_inventory(pending, inv)
        if args.preview:
            return {
                "entries": len(inv["entries"]),
                "required_components": hard,
                "verify_before_lock": [
                    [r["label"], r["expected"]] for r in inv["entries"]
                ],
            }
        return invoke("inventory", w, k, args.file)
    if cmd == "packet":
        from question_view import inspect_guide
        result = packet(w, k, task, plan, args.short)
        path = w / "guides" / (k + ".json")
        if path.is_file():
            result.update(inspect_guide(path))
        return result
    if cmd == "detail":
        return packet(w, k, task, plan, detail_ids=args.numbers)
    if cmd == "report":
        report = parse(args.file)
        if args.reuse:
            reuse = parse(q / "reuse.json")
            need(
                reuse["request"] == report["request"] and reuse["evidence"],
                "无可复用的已核实观察项",
            )
            from changes import suggestions

            req = parse(q / "pending.json")
            verified = suggestions(req, review.history(q), review.form(req))
            need(verified == reuse["evidence"], "旧证据已变化，重新核对")
            for field, values in verified.items():
                for key, entry in values.items():
                    if report[field].get(key) == "":
                        report[field][key] = entry
        with tempfile.TemporaryDirectory(dir=q) as tmp:
            file = Path(tmp) / "report.json"
            save(file, report)
            return invoke("record", w, k, file)
    raise ValueError("未知命令")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("probe")
    for name in (
        "start",
        "board",
        "draft",
        "observe",
        "guide",
        "talk",
        "locate",
        "repair",
        "questions",
        "submit",
        "packet",
        "detail",
        "suite",
        "decide",
        "verify",
        "focus",
        "inventory",
        "report",
        "batch",
    ):
        p = sub.add_parser(name)
        p.add_argument("work", type=Path)
        if name == "suite":
            continue
        if name == "packet":
            p.add_argument("--short", action="store_true")
        if name == "focus":
            p.add_argument("--reviewer", required=True)
            p.add_argument("--preview", action="store_true")
        if name == "batch":
            p.add_argument("ids", nargs="*")
            p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
            p.add_argument("--drafts", action="store_true")
        else:
            p.add_argument("lesson")
        if name in ("verify", "board"):
            p.add_argument("file", nargs="?", type=Path)
        if name == "detail":
            p.add_argument("numbers", nargs="+", type=int)
        if name == "repair":
            p.add_argument("--apply", type=Path)
        if name in ("talk", "locate", "questions", "report", "inventory", "decide"):
            p.add_argument("file", type=Path)
        if name == "inventory":
            p.add_argument("--preview", action="store_true")
        if name == "report":
            p.add_argument("--reuse", action="store_true")
        if name == "draft":
            p.add_argument("--defer", action="store_true")
        if name == "submit":
            p.add_argument("--author", required=True)
            p.add_argument("--subject", default="general")
            p.add_argument("--response")
    args = parser.parse_args()
    result = browser({"probe": True}) if args.command == "probe" else execute(args)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    if result.get("errors"):
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except (
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        AttributeError,
        OSError,
        subprocess.SubprocessError,
    ) as e:
        print(type(e).__name__, str(e), file=sys.stderr)
        sys.exit(2)
