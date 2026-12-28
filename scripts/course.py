#!/usr/bin/env python3
"""Create and inspect portable OpenClass courses. Network needed for setup and selected GitHub sources."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
import venv
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
MARK = re.compile(r"\[\[visual:([A-Za-z0-9_-]+)\]\]")
PURPOSES = ("personal", "public")
PURPOSE_QUESTION = (
    "这批课是仅供自己学习，还是要提供给他人学习？"
    "请选择个人学习（按资料学习）或公共传播（含授课、分享或销售，按目标创作替代内容）。"
)


def purpose_gate(args):
    """Run before the picker, file access, network fetches or loading Studio."""
    if args.cmd in ("discover", "intake"):
        selections = set(args.purpose or [])
        purpose = selections.pop() if len(selections) == 1 else None
    elif hasattr(args, "work"):
        work = args.work.resolve()
        records = [
            parse(work / name)
            for name in ("sources.json", "intent.json", "plan.json")
            if (work / name).is_file()
        ]
        choices = [r["purpose"] for r in records if "purpose" in r]
        purpose = choices[0] if choices else None
        need(all(p == purpose for p in choices), "用途有变，请保留原批次，按新用途另建批次")
    else:
        return
    if purpose not in PURPOSES:
        print(
            json.dumps(
                {
                    "status": "ask_user",
                    "questions": [PURPOSE_QUESTION],
                    "message": PURPOSE_QUESTION,
                },
                ensure_ascii=False,
            )
        )
        raise SystemExit(3)
    return purpose


def need(ok, message):
    if not ok:
        raise ValueError(message)


def nonempty(v):
    return isinstance(v, str) and bool(v.strip())


def fingerprint(obj):
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def filehash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse(path):
    def pairs(items):
        need(len(items) == len(dict(items)), f"{path}: duplicate JSON key")
        return dict(items)

    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=pairs)


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
    os.replace(f.name, path)


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], text=True, capture_output=True, timeout=25, check=False
    ).stdout.strip()


STUDIO = "dc91a28d8898c869bf68c790aee0796573a5d24e"
STUDIO_URL = "https://github.com/Qianhao-Li/openclass-studio.git"
CACHE = (
    Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")).expanduser().resolve()
    / "openclass-course"
)
DEFAULT = CACHE / ("studio-" + STUDIO[:12])
BOARD_FILES = (
    ".cache/interactive-visuals/components/oc-author.cjs",
    ".cache/interactive-visuals/components/oc-catalog.json",
    ".cache/interactive-visuals/components/json-render.js",
    ".cache/interactive-visuals/components/json-render.css",
    "apps/api/openclass_core/services/teaching_agent/visual_tools.py",
)


SPEC = "0d4d6a6a30d28b61830e54c70e4081eae834fd3a"
READER = CACHE / ("agentpkg-" + SPEC[:12])


def install_reader():
    if (READER / "ready").is_file():
        return
    need(sys.version_info >= (3, 11), "The reader requires Python 3.11+")
    venv.EnvBuilder(with_pip=True).create(READER)
    subprocess.run(
        [
            str(READER / "bin/python"),
            "-m",
            "pip",
            "install",
            "git+https://github.com/Qianhao-Li/agent-package-spec.git@" + SPEC,
        ],
        check=True,
    )
    subprocess.run(
        [str(READER / "bin/python"), "-c", "from agentpkg import inspect_ridoc"], check=True
    )
    (READER / "ready").write_text(SPEC)


def reader(args):
    need((READER / "ready").is_file(), "Run course.py setup --reader-only first")
    binary = str(READER / "bin/agentpkg")
    if args.cmd == "inspect":
        extra = ["--lesson", args.lesson] if args.lesson else []
        if args.include_text:
            extra.append("--include-text")
        subprocess.run([binary, "inspect-ridoc", str(args.source.resolve()), *extra], check=True)
    else:
        subprocess.run(
            [binary, "convert-ridoc", str(args.source.resolve()), "-o", str(args.output.resolve())],
            check=True,
        )
        subprocess.run([binary, "profiles", str(args.output.resolve())], check=True)


def install_studio(target, revision):
    """Install only the pinned public checkout, outside any application or skill folder."""
    CACHE.mkdir(exist_ok=True, parents=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=CACHE) as temp:
            stage = Path(temp) / "studio"
            subprocess.run(["git", "init", "--quiet", str(stage)], check=True)
            subprocess.run(
                ["git", "fetch", "--quiet", "--depth=1", STUDIO_URL, revision], cwd=stage, check=True
            )
            subprocess.run(
                ["git", "checkout", "--quiet", "--detach", "FETCH_HEAD"], cwd=stage, check=True
            )
            need(git(stage, "rev-parse", "HEAD") == revision, "Unexpected Studio revision")
            stage.rename(target)
    need(
        not target.is_symlink()
        and git(target, "rev-parse", "HEAD") == revision
        and not git(target, "status", "--porcelain", "--untracked-files=no"),
        "Existing Studio cache differs from the expected source.",
    )
    if (
        not (target / ".cache/interactive-visuals/components/echarts.js").is_file()
        or not (target / ".venv/bin/python").exists()
        or not all((target / name).is_file() for name in BOARD_FILES)
    ):
        subprocess.run(["npm", "run", "studio:setup"], cwd=target, check=True)
    print("Studio ready", target)


def setup():
    install_studio(DEFAULT, STUDIO)


def runtime(*, board=False):
    configured = os.environ.get("OPENCLASS_ROOT")
    if board:
        # Older installations set OPENCLASS_ROOT for the message renderer.
        # An explicit board root always wins, and must support the native teacher.
        if configured and not all((Path(configured).expanduser() / f).is_file() for f in BOARD_FILES):
            configured = None
        configured = os.environ.get("OPENCLASS_BOARD_ROOT") or configured
    root = Path(configured or DEFAULT).expanduser().resolve()
    if board:
        need(all((root / f).is_file() for f in BOARD_FILES),
             "请运行 course.py setup 或将 OPENCLASS_BOARD_ROOT 指向含课堂工具的 Studio。")
    need(
        all(
            (root / x).is_file()
            for x in (
                ".venv/bin/python",
                "apps/api/openclass_core/services/ridoc_v3.py",
                "packages/studio-ui/src/lib/markdown.ts",
                "node_modules/esbuild/package.json",
                ".cache/interactive-visuals/components/echarts.js",
                "scripts/board-component-preview.mjs",
            )
        ),
        "Run course.py setup once or set OPENCLASS_ROOT to a prepared public OpenClass Studio checkout.",
    )
    return root


def pick():
    need(sys.platform == "darwin", "请传入附件的本地路径")
    script = """set chosen to choose file with prompt "选择教材、练习或答案，可按住 Command 多选" with multiple selections allowed
set paths to {}
repeat with x in chosen
set end of paths to POSIX path of x
end repeat
set AppleScript's text item delimiters to ASCII character 30
return paths as text"""
    r = subprocess.run(
        ["/usr/bin/osascript", "-e", script], capture_output=True, text=True, check=False
    )
    if r.returncode:
        raise ValueError("选择已取消" if "-128" in r.stderr else r.stderr)
    return [Path(x) for x in r.stdout.rstrip("\n").split(chr(30))]


def intake(work, files, purpose, brief=None, mode=None):
    from teaching import STYLE
    from workshop import VERSION

    need(purpose in PURPOSES, PURPOSE_QUESTION)
    need(
        not (work / "sources.json").exists(),
        "已有资料清单，续做请用 status。新批次使用新的工作目录。",
    )
    if mode == "problems":
        from problems import papers

        files = list(papers(files, work))
    sources, seen = {}, set()
    for raw in files:
        import structure

        sid = f"s{len(sources) + 1}"
        meta = {}
        if str(raw).startswith("https://"):
            path, meta = structure.github(
                str(raw), work, f"repo-{len(sources) + 1}-{fingerprint(str(raw))[:8]}"
            )
        else:
            path = Path(raw).expanduser().resolve(strict=True)
        need(path.is_file() or path.is_dir(), f"Expected a selected file or directory: {path}")
        d = (
            structure.project(path, work)
            if path.is_dir()
            else {
                "path": str(path),
                "title": path.name,
                "sha256": filehash(path),
                "bytes": path.stat().st_size,
            }
        )
        d.update(meta)
        h = d["sha256"]
        if h in seen and mode != "problems":
            print(f"跳过内容完全相同的副本 {path.name}", file=sys.stderr)
            continue
        seen.add(h)
        if path.is_file() and path.suffix.lower() == ".pdf":
            import pypdfium2 as pdf

            with pdf.PdfDocument(path) as doc:
                d["pages"] = len(doc)
                d["outline"] = []
                for entry in doc.get_toc():
                    dest = entry.get_dest()
                    index = dest.get_index() if dest is not None else None
                    page = index + 1 if index is not None and 0 <= index < len(doc) else -1
                    d["outline"].append([entry.level + 1, entry.get_title(), page])
        sources[sid] = d
    need(
        sources or (mode == "goal" and nonempty(brief)),
        "请提供资料，纯目标制课用 --mode goal --brief 指定目标",
    )
    save(
        work / "sources.json",
        {
            "batch": uuid.uuid4().hex,
            "purpose": purpose,
            "teaching_style": STYLE,
            "board_workflow": VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": sources,
            **({"design_mode": mode} if mode else {}),
            "brief": brief or "",
        },
    )
    (work / "lessons").mkdir(exist_ok=True)
    return {
        k: {
            **{a: b for a, b in v.items() if a not in ("outline", "path", "members")},
            "bookmarks": len(v.get("outline", [])),
        }
        for k, v in sources.items()
    }


def verify(src):
    p = Path(src["path"])
    if src.get("kind") == "project":
        from structure import project_digest

        need(
            p.is_dir()
            and project_digest(p, Path(src["ignore_batch"]) if src.get("ignore_batch") else None)
            == src["sha256"],
            "项目快照已变化，请核对版本并重新整理",
        )
        return p
    need(p.is_file() and filehash(p) == src["sha256"], f"原件缺失或已变化 {src['title']}")
    return p


def pages(work, sid, numbers, scale):
    import pypdfium2 as pdf

    src = parse(work / "sources.json")["files"][sid]
    need(ID.fullmatch(sid) and "pages" in src and 0.5 <= scale <= 5, "Expected PDF and scale 0.5–5")
    out = work / "pages" / sid
    out.mkdir(parents=True, exist_ok=True)
    result = []
    with pdf.PdfDocument(verify(src)) as doc:
        for n in dict.fromkeys(numbers):
            need(1 <= n <= len(doc), f"PDF page {n} out of range")
            page = doc[n - 1]
            base = out / str(n)
            page.render(scale=scale).to_pil().save(str(base) + ".png")
            text = page.get_textpage().get_text_bounded()
            page.close()
            base.with_suffix(".txt").write_text(text, encoding="utf-8")
            result.append({"page": n, "image": str(base) + ".png", "text_chars": len(text)})
    return result


def labels(values, context):
    need(
        isinstance(values, list)
        and all(nonempty(v) for v in values)
        and len(values) == len(set(values)),
        f"{context} 应为无重复字符串数组",
    )
    return set(values)


def tasks(work):
    from planning import guard

    if (work / "structure.json").exists() and not (work / "plan.json").is_file():
        raise ValueError("先核对 structure.json、处理 planning.json 中的问题并运行 arrange。")
    inventory, plan = parse(work / "sources.json"), parse(work / "plan.json")
    guard(work, plan)
    purpose = inventory.get("purpose", plan.get("purpose"))
    need(purpose in PURPOSES, PURPOSE_QUESTION)
    if purpose == "public":
        need(
            plan.get("publication") and plan.get("planning_hash") and plan.get("chapters"),
            "公共课请通过 discover、arrange 生成目标与替代清单",
        )
    need(
        nonempty(plan["title"]) and nonempty(plan["brief"]) and plan["lessons"],
        "请填写课程名、需求和课次",
    )
    by_id = {}
    checked = set()
    for order, row in enumerate(plan["lessons"], 1):
        key = row["id"]
        need(
            ID.fullmatch(key) and key.casefold() not in by_id and nonempty(row["title"]),
            "课次 ID 无效或重复",
        )
        if not row["sources"]:
            need(
                (purpose == "public" or plan.get("mode") in {"problems", "goal"})
                and plan.get("chapters")
                and row.get("design", {}).get("origin") == "original"
                and nonempty(row["design"].get("exercise")),
                key + " 缺原件或原创任务依据",
            )
        need(labels(row["items"], key), key + " 缺待覆盖的知识点或题号")
        refs = []
        for ref in row["sources"]:
            sid = ref["id"]
            src = inventory["files"][sid]
            if sid not in checked:
                verify(src)
                checked.add(sid)
            need(nonempty(ref.get("loc")) or ref.get("pages"), key + " 缺页或段落位置")
            if "pages" in src:
                nums = ref["pages"]
                need(
                    isinstance(nums, list)
                    and nums
                    and all(type(n) is int and 1 <= n <= src["pages"] for n in nums)
                    and len(set(nums)) == len(nums),
                    key + " PDF 页码错误",
                )
            else:
                need("pages" not in ref and nonempty(ref["loc"]), key + " 非 PDF 用 loc 定位")
            refs.append({**ref, "title": src["title"], "sha256": src["sha256"]})
        task = {**row, "sources": refs, "brief": plan["brief"], "batch": inventory["batch"]}
        task["source_display"] = plan["source_display"]
        task["purpose"] = purpose
        if purpose == "public":
            task["publication"] = {
                "audience": plan["publication"]["audience"],
                "materials": {
                    k: plan["publication"]["materials"][k]
                    for k in row["items"]
                    if k in plan["publication"]["materials"]
                },
            }
        if style := inventory.get("teaching_style") or plan.get("teaching_style"):
            task["teaching_style"] = style
        if "purpose" in inventory and inventory.get("board_workflow"):
            task["board_workflow"] = inventory["board_workflow"]
        # An explicitly confirmed pre-1.6 personal batch can keep its existing drafts.
        if purpose == "personal" and "purpose" not in inventory:
            task["task_sha256"] = fingerprint({k: v for k, v in task.items() if k != "purpose"})
        else:
            task["task_sha256"] = fingerprint(task)
        task["order"] = order
        by_id[key.casefold()] = task
    return inventory, plan, list(by_id.values())


def write_tasks(work, rows):
    from publication import author_view

    for folder in ("boards", "lessons", "questions"):
        (work / folder).mkdir(exist_ok=True)
    for row in rows:
        save(work / "tasks" / (row["id"] + ".json"), author_view(row))


def check_text(s):
    need(nonempty(s), "正文或问答为空")
    clean = re.sub(r"(?ms)^~~~.*?^~~~[ \t]*$|^\x60{3}.*?^\x60{3}[ \t]*$|\x60[^\x60\n]*\x60", "", s)
    need(
        not re.search(
            r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|</?[A-Za-z][\w-]*(?:\s[^<>]*?)?/?>|!\[[^\]]*\]\(",
            clean,
        ),
        "正文含控制字符、HTML 或外部图片",
    )
    need(
        not re.search(r"[\t\r\n](?:rac|ext|imes|heta|ight|egin|u|abla|eq|cdot)\b", clean),
        "疑似 JSON 转义损坏，核对原式并用 JSON 序列化器写入",
    )


def validate(draft, task):
    key = task["id"]
    need(
        draft["id"] == key and draft["task_sha256"] == task["task_sha256"],
        key + " 与当前任务或原件不匹配，请复核变更",
    )
    check_text(draft["summary"])
    used, placed = set(), []
    need(draft["sections"], key + " 空板书")
    for i, s in enumerate(draft["sections"], 1):
        label = f"{key} §{i}"
        check_text(s["title"])
        check_text(s["body"])
        need(
            "\n" not in s["title"]
            and (draft.get("_board_first") or not re.search(r"(?m)^#{1,2}\s", s["body"])),
            label + " 标题由打包器生成",
        )
        placed += MARK.findall(s["body"])
        need("[[visual:" not in MARK.sub("", s["body"]), label + " 无效图位")
        items = labels(s["items"], label)
        used.update(items)
        taught = set()
        need(
            s["turns"] and s["turns"][0].get("kind", "explain") == "explain", label + " 缺按序主讲"
        )
        for turn in s["turns"]:
            need(turn.get("kind", "explain") in ("explain", "followup"), label + " 问答类型错误")
            for field in ("ask", "answer"):
                check_text(turn[field])
                need("[[visual:" not in turn[field], label + " 对话请直接指图名")
            q = labels(turn.get("items", []), label)
            need(q <= items, f"{label} 讲解引用了本段之外的条目 {q - items}")
            if turn.get("kind", "explain") == "explain":
                taught.update(q)
        need(items == taught, f"{label} 未主讲 {items - taught}")
    need(set(task["items"]) == used, f"{key} 板书与原件清单差异 {used ^ set(task['items'])}")
    need(
        len(placed) == len(set(placed)) and set(placed) == set(draft.get("visuals", {})),
        key + " 图位缺失、重复或有未用资源",
    )
    for field in ("ask", "answer"):
        check_text(draft["closing"][field])
        need("[[visual:" not in draft["closing"][field], key + " 末轮残留图位")


def run(args, root):
    if args.cmd == "doctor":
        return {
            "openclass": str(root),
            "chat_renderer": str(runtime()),
            "board_tools": (root / ".cache/interactive-visuals/components/oc-author.cjs").is_file(),
            "reader": SPEC if (READER / "ready").is_file() else None,
            "commit": git(root, "rev-parse", "HEAD"),
            "python": sys.version.split()[0],
            "components": (root / ".cache/interactive-visuals/reading-capture.js").exists(),
            "node": subprocess.check_output(["node", "-v"], text=True).strip(),
        }
    work = args.work.resolve()
    if args.cmd in ("intake", "discover"):
        files = intake(
            work,
            args.files + (pick() if args.pick else []),
            args.purpose,
            args.brief,
            getattr(args, "mode", None),
        )
        if args.cmd == "intake":
            return files
    if args.cmd in ("discover", "scan"):
        from structure import scan

        inventory = parse(work / "sources.json")
        index = scan(work, inventory)
        mode = inventory.get("design_mode")
        if not (work / "intent.json").exists():
            intent = {
                "brief": inventory.get("brief", ""),
                "roles": {},
                "source_display": None,
                "purpose": args.purpose,
            }
            if args.purpose == "public":
                intent["publication"] = {
                    "audience": "",
                    "inputs": dict.fromkeys(inventory["files"], ""),
                    "materials": {},
                }
            if mode or args.purpose == "public":
                intent["design"] = {"learner": "", "target": "", "modules": [], "final": {}}
            if mode:
                intent.update(mode=mode)
                if mode == "goal" and not inventory["files"]:
                    intent["source_display"] = {"mode": "none"}
            save(
                work / "intent.json",
                intent,
            )
        if mode == "problems":
            import problems

            problems.seed(work, inventory)
        if args.cmd == "discover":
            save(
                work / "planning.json",
                {
                    "status": "design_course" if mode == "goal" else "review_sources",
                    "message": "Read sources and resolve intent before authoring.",
                },
            )
        return {
            "purpose": args.purpose,
            "sources": index,
            "structure": str(work / "structure.json"),
            "next": "按 references/publication.md 提炼目标、安排替代并运行 arrange"
            if args.purpose == "public"
            else "按 references/design.md 填写教学设计并运行 arrange"
            if mode
            else "Review the materials. Confirm course structure and source visibility with the author, then run arrange.",
            **({"queue": problems.queue(work, inventory)} if mode == "problems" else {}),
        }
    if args.cmd == "queue":
        import problems

        inv = parse(work / "sources.json")
        need(parse(work / "intent.json").get("mode") == "problems", "queue 适用于题库模式")
        for src in inv["files"].values():
            verify(src)
        problems.seed(work, inv)
        return problems.queue(work, inv, args.limit)
    if args.cmd == "arrange":
        from planning import arrange

        inventory = parse(work / "sources.json")
        save(work / "planning.json", {"status": "review_sources", "message": "Planning pending"})
        info = arrange(work, inventory)
        if info["status"] != "ready":
            return info
        _, _, rows = tasks(work)
        write_tasks(work, rows)
        return {**info, "tasks": str(work / "tasks")}
    if args.cmd == "pages":
        return pages(work, args.source, args.numbers, args.scale)
    if (
        args.cmd == "status"
        and (work / "structure.json").is_file()
        and (work / "planning.json").is_file()
    ):
        state = parse(work / "planning.json")
        if state.get("status") != "ready":
            return state
    from citations import question, render, review_text
    from teaching import compile_draft

    # Legacy hand-authored plans and saved batches also need the author's choice.
    if (work / "plan.json").is_file():
        current = parse(work / "plan.json")
        prompt = question(current.get("source_display"), parse(work / "sources.json")["files"])
        if prompt:
            return {"status": "ask_user", "message": prompt, "questions": [prompt]}
    inv, plan, rows = tasks(work)
    if plan["source_display"]["mode"] != "all":
        review_text(plan["title"], plan.get("overview"), *plan.get("packages", {}).values())
    if args.cmd == "plan":
        write_tasks(work, rows)
        return {"planned": len(rows), "tasks": str(work / "tasks")}
    selected = set(getattr(args, "ids", []))
    if args.cmd == "check" and args.isolated:
        need(len(selected) == 1, "--isolated 每次核验一节课")
    if args.cmd in ("prepare", "board", "deepen", "guide", "listen", "review", "inventory", "record"):
        selected = {args.lesson}
    need(selected <= {t["id"] for t in rows}, "未知课次")
    import board_first
    import publication
    import review
    import workshop

    if args.cmd == "board":
        from studio_board import author

        task = next(t for t in rows if t["id"] == args.lesson)
        return author(root, work, task, args.file, args.rules)
    if args.cmd in ("prepare", "deepen", "guide"):
        task = next(t for t in rows if t["id"] == args.lesson)
        if args.cmd == "prepare":
            return workshop.prepare(work, task)
        if args.cmd == "deepen":
            return workshop.deepen(root, work, task)
        return board_first.guide(root, work, task)
    if args.cmd in ("inventory", "record"):
        task = next(t for t in rows if t["id"] == args.lesson)
        return review.submit(work, task, plan, args)
    restricted = publication.restricted_text(plan) if args.purpose == "public" else set()
    ready, failures = [], {}
    for task in rows:
        key = task["id"]
        if selected and key not in selected:
            continue
        f = work / "lessons" / (key + ".json")
        try:
            if not f.is_file() and workshop.active(work, task):
                failures[key] = workshop.next_step(work, task)
                continue
            need(f.is_file(), "待撰写")
            raw = board_first.read(work, task, without_questions=args.cmd == "listen")
            draft = compile_draft(raw, task)
            validate(draft, task)
            if task["purpose"] == "public":
                publication.validate_content(task, draft)
            result = render(task, draft)
            if task["purpose"] == "public":
                publication.add_credits(task, result)
                publication.check_reuse(task, result, plan, restricted)
            if args.cmd == "listen":
                return {
                    "lesson": key,
                    "lecture_sha256": raw["_lecture_sha256"],
                    "sections": len(raw["sections"]),
                    "lectures": len(raw["lectures"]),
                }
            ready.append((task, result))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
            failures[key] = str(e)
    if args.cmd == "status" or args.cmd == "audit":
        reviews = {t["id"]: review.state(work, t, plan) for t, _ in ready}
        complete = not (failures or plan.get("unresolved")) and all(
            v == "pass" for v in reviews.values()
        )
        public = args.purpose == "public"
        if args.cmd == "audit":
            need(public and complete, "公共课请先完成全部课节和独立审阅")
            return publication.audit(work, plan, rows, args.file)
        audited = public and complete and publication.approved(work, plan, rows)
        return {
            "purpose": args.purpose,
            **({"course_audit": "pass" if audited else "pending"} if public else {}),
            "planned": len(rows),
            "structure_ready": [t["id"] for t, d in ready],
            "remaining": failures,
            "reviews": reviews,
            "approved": [k for k, value in reviews.items() if value == "pass"],
            "deferred_questions": list(plan.get("unresolved", {})),
            "ready_to_build": complete and (not public or audited),
        }
    if args.cmd == "build" and args.purpose == "public":
        need(not args.partial, "公共课须完整审阅，请用 check 查看未完稿")
        need(publication.approved(work, plan, rows), "请先用 audit 完成当前版本整套传播审阅")
    if args.cmd == "build" and plan.get("unresolved"):
        need(args.partial, "题库仍有未解决题目，请先核实或使用 --partial 交付进度版")
    if failures and args.cmd == "build" and not args.partial:
        raise ValueError(f"请补齐或使用 --partial 生成进度版 {failures}")
    need(ready, f"无可打包课次 {failures}")
    import native

    result = native.deliver(root, work, args, inv, plan, ready, failures)
    if args.cmd == "review":
        task, draft = ready[0]
        return review.prepare(work, task, plan, inv, draft, args)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    setup_cmd = sub.add_parser("setup", help="Install the pinned public reader and Studio tooling")
    setup_cmd.add_argument(
        "--reader-only", action="store_true", help="Install just the small Agent Package CLI"
    )
    inspect = sub.add_parser("inspect", help="Inspect an existing RIDOC 3.x teaching script")
    inspect.add_argument("source", type=Path)
    inspect.add_argument("--lesson")
    inspect.add_argument("--include-text", action="store_true")
    convert = sub.add_parser(
        "convert", help="Preserve the RIDOC and create a validated Agent Package"
    )
    convert.add_argument("source", type=Path)
    convert.add_argument("output", type=Path)
    for cmd in (
        "intake",
        "discover",
        "queue",
        "scan",
        "arrange",
        "pages",
        "plan",
        "status",
        "prepare",
        "board",
        "deepen",
        "guide",
        "listen",
        "check",
        "review",
        "inventory",
        "record",
        "audit",
        "build",
    ):
        p = sub.add_parser(cmd)
        p.add_argument("work", type=Path)
        if cmd in ("intake", "discover"):
            p.add_argument(
                "--purpose",
                action="append",
                choices=PURPOSES,
                help="Explicit user choice, no default",
            )
            p.add_argument("--pick", action="store_true")
            p.add_argument("files", nargs="*")
            p.add_argument("--brief", help="User request in its original language")
        if cmd == "discover":
            p.add_argument(
                "--mode", choices=("problems", "goal"), help="Question bank or backward goal design"
            )
        if cmd == "queue":
            p.add_argument(
                "--limit", type=int, help="Show at most this many unresolved question IDs"
            )
        if cmd == "pages":
            p.add_argument("source")
            p.add_argument("numbers", nargs="+", type=int)
            p.add_argument("--scale", type=float, default=2)
        if cmd in ("check", "review"):
            p.add_argument("--isolated", action="store_true", help="Store a per-lesson check result")
        if cmd == "check":
            p.add_argument("ids", nargs="*")
        if cmd in ("prepare", "board", "deepen", "guide", "listen", "review", "inventory", "record"):
            p.add_argument("lesson")
        if cmd == "board":
            p.add_argument("file", type=Path, nargs="?")
            p.add_argument("--rules", action="store_true")
        if cmd == "review":
            from review import SUBJECTS

            p.add_argument("--author", required=True, help="Writing agent identifier")
            p.add_argument("--subject", choices=SUBJECTS, default="general")
            p.add_argument("--response", help="Changes or source evidence since the prior review")
        if cmd in ("inventory", "record"):
            p.add_argument("file", type=Path)
        if cmd == "audit":
            p.add_argument("file", type=Path, nargs="?", help="Completed course-wide review")
        if cmd == "build":
            p.add_argument("output", type=Path)
            p.add_argument("--partial", action="store_true")
    args = ap.parse_args()
    if args.cmd == "setup":
        install_reader()
        if not args.reader_only:
            setup()
        return
    if args.cmd in ("inspect", "convert"):
        return reader(args)
    args.purpose = purpose_gate(args)
    root = None
    if (
        args.cmd in ("doctor", "board", "deepen", "guide", "check", "review", "build", "pages")
        or (
            args.cmd in ("intake", "discover")
            and (
                args.pick
                or getattr(args, "mode", None) == "problems"
                or any(Path(x).suffix.lower() == ".pdf" for x in args.files)
            )
        )
        or (
            args.cmd == "scan"
            and any("pages" in s for s in parse(args.work / "sources.json")["files"].values())
        )
    ):
        root = runtime(board=args.cmd in {"doctor", "board", "deepen", "guide", "check", "review", "build"})
        if Path(sys.prefix).resolve() != (root / ".venv").resolve():
            os.execv(
                str(root / ".venv/bin/python"),
                [
                    str(root / ".venv/bin/python"),
                    "-B",
                    str(Path(__file__).resolve()),
                    *sys.argv[1:],
                ],
            )
        sys.path.insert(0, str(root / "apps/api"))
    result = run(args, root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if isinstance(result, dict) and result.get("status") in {
        "ask_user",
        "review_sources",
        "design_course",
    }:
        raise SystemExit(3)


if __name__ == "__main__":
    try:
        main()
    except (
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"{type(exc).__name__} {exc}", file=sys.stderr)
        sys.exit(2)
