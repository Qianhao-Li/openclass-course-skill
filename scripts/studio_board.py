"""The host is the teacher. Run Studio's board tools locally, without a second model or chat."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

from course import ID, MARK, check_text, fingerprint, need, parse, save


def _rules():
    from openclass_core.services.interactive_visuals import composition_author as oc
    from openclass_core.services.teaching_agent import visual_tools

    # The host supplies any custom program through native.visual, not a second AI.
    oc.catalog()
    context = SimpleNamespace(tools={}, instruction="")
    visual_tools.offer(context, visual_tools.ComposeOrModel, experiments=True, native=False)
    return {
        "instructions": context.instruction.strip(),
        "groups": list(oc.GROUPS),
        "tools": ["write", "illustrate", "visual_guide", "read_board", "revise_visual"],
        "local": "当前作者直接用 flow.py board W L 操作文件写右侧。每道题先完整交代问题，"
        "把必要图形接在首次需要观察的文字后，继续推导。不需要图时只用 write。"
        "illustrate 指定图位 id。定制实验的 figure 由作者直接给出原生 spec/source。"
        "本步不写聊天，不另发模型请求。详见 references/studio-board.md。",
    }


def _figure(raw):
    figure = dict(raw)
    if "payload" in figure:
        need("payload_json" not in figure, "payload 与 payload_json 二选一")
        figure["payload_json"] = json.dumps(
            figure.pop("payload"), ensure_ascii=False, allow_nan=False
        )
    return figure


def _native_figure(root, work, teacher, stage, key, raw):
    """Specialist resources still go through the skill's checked offline writers."""
    import native
    from openclass_core.services.teaching_agent import classroom_visual, visual_tools
    from presets import expand
    from review import visual_roles

    data = expand(raw)
    spec = data.get("spec", data)
    policy = classroom_visual.policy_for(teacher)
    labels = [str(spec.get(k, "")) for k in ("title", "description", "purpose", "caption")]
    media = {"chart"}
    if "interaction" in visual_roles(data):
        media.add("interactive")
    tree = dict(teacher.document.content_json)
    blocks = list(tree["content"])
    pos = len(blocks)
    while pos and blocks[pos - 1]["type"] == "citationReference":
        pos -= 1
    need(
        visual_tools._permission(policy, labels, blocks, pos, media),
        "此处不允许使用该图示",
    )
    identity = native.ident("visual", teacher.document.id, key)
    node, files, report = native.visual(root, work, data, identity)
    stage.archive.assets.update(files)
    blocks.insert(pos, node)
    teacher.document = native.rebuild_document_from_content_json(
        teacher.document, {**tree, "content": blocks}
    )
    return identity, {
        "id": key,
        "title": spec.get("title", spec.get("caption")),
        "engine": report["engine"],
    }


def _save_pair(stem, text, meta, checked):
    """Roll back both author files if the native projection loses any part of the draft."""
    md, js = stem.with_suffix(".md"), stem.with_suffix(".json")
    previous = {p: p.read_bytes() if p.is_file() else None for p in (md, js)}
    md.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=md.parent) as temp:
        staged = Path(temp) / "body"
        staged.write_text(text + "\n", encoding="utf-8")
        try:
            save(js, meta)
            os.replace(staged, md)
            return checked()
        except BaseException:
            for path, data in previous.items():
                if data is None:
                    path.unlink(missing_ok=True)
                else:
                    staged.write_bytes(data)
                    os.replace(staged, path)
            raise


def _session(root, work, task, request, stage):
    import native
    from board_first import _board, render_board
    from citations import review_text
    from openclass_core.services.interactive_visuals import composition_author as oc
    from openclass_core.services.rich_document import build_document
    from openclass_core.services.teaching_agent.classroom import Teacher
    from openclass_core.services.teaching_agent.classroom_visual import load_spec

    stem = work / "boards" / task["id"]
    need(
        stem.parent.resolve().is_relative_to(work)
        and not any(stem.with_suffix(x).is_symlink() for x in (".md", ".json")),
        "板书必须保存在本课工作区内",
    )
    text, meta, version = "", {}, None
    if stem.with_suffix(".md").exists():
        text, meta, version = _board(work, task)
    else:
        need(not stem.with_suffix(".json").exists(), "板书缺正文，先核对原附表")
    calls = request.get("calls")
    need(
        isinstance(calls, list) and calls and all(isinstance(c, dict) for c in calls),
        "需要有序 calls 数组",
    )
    need(request.keys() <= {"calls", "base", "teaching_level", "language"}, "请核对板书操作字段")
    writing = any(c.get("tool") not in ("read_board", "visual_guide") for c in calls)
    if writing:
        import workshop

        need(request.get("base") == version, "板书已变化，先用 board 读取当前版本及图位")
        if workshop.active(work, task):
            workshop.preparation(work, task)
        if "teaching_level" in request:
            level = request["teaching_level"]
            need(type(level) is int and 1 <= level <= 6, "核对讲解标题层级")
            meta["teaching_level"] = level

    # _board expands legacy presets for reading. Preserve unchanged author input on disk.
    sidecar = stem.with_suffix(".json")
    stored = parse(sidecar) if sidecar.is_file() else {}
    stored.update({k: v for k, v in meta.items() if k != "visuals"})
    visuals = meta.setdefault("visuals", {})
    if text:
        doc, blobs, _ = native.prepare_board(
            root,
            work,
            task,
            {
                "_board_first": True,
                "sections": [{"body": text}],
                "visuals": visuals,
            },
        )
        stage.archive.assets.update(blobs)
    else:
        doc = build_document(
            title=task["title"],
            content_text="",
            document_id=native.ident("doc", task["batch"], task["id"]),
        )
    # A private turn carries only this lesson. No account storage, search or conversation tools.
    context = SimpleNamespace(owner_user_id=native.OWNER, lesson_id=task["id"])

    def check_current():
        if version is None:
            need(
                not stem.with_suffix(".md").exists() and not sidecar.exists(),
                "已有新稿，请重新读取",
            )
        else:
            need(_board(work, task)[2] == version, "板书版本已变化，请重新读取")

    # One command owns this lesson lock. Recheck the old revision just before commit.
    turn = SimpleNamespace(context=context, check=lambda: None)
    req = SimpleNamespace(
        message=task.get("brief") or task["title"],
        conversation=[],
        board_visual_mode="proactive",
        turn_id=fingerprint([task["task_sha256"], version]),
    )
    teacher = Teacher(
        turn,
        req,
        SimpleNamespace(title=task["title"], board_document=doc),
        SimpleNamespace(searchable=False, adapter=None),
        writable=True,
        activity=None,
        cancelled=None,
    )
    names = {name: native.ident("visual", doc.id, name) for name in visuals}
    results = []
    for number, call in enumerate(calls, 1):
        tool = call.get("tool")
        need(
            tool in ("write", "illustrate", "read_board", "visual_guide", "revise_visual"),
            f"第 {number} 步只接受板书工具",
        )
        args = dict(call.get("arguments", {}))
        need(
            call.keys() <= {"tool", "arguments", "id"},
            "操作按 tool、arguments 和图位 id 填写",
        )
        key = call.get("id")
        specialist = None
        if tool == "illustrate":
            need(
                isinstance(key, str) and ID.fullmatch(key) and key not in names,
                "请提供唯一图位 id",
            )
            fig = args["figure"]
            need(isinstance(fig, dict), "figure 应是图形对象")
            if (
                "image" in fig
                or "preset" in fig
                or "spec" in fig
                or fig.get("engine")
                in {
                    "parameter",
                    "functions",
                    "activity",
                    "echarts",
                    "mermaid",
                    "markmap",
                }
            ):
                specialist = args.pop("figure")
            else:
                need(
                    fig.get("engine") != "experiment",
                    "定制实验由作者给出完整的 spec/source",
                )
                args["figure"] = _figure(fig)
        elif tool in ("read_board", "revise_visual"):
            field = "visual_id" if tool == "read_board" else "component_id"
            if key is not None:
                need(key in names and field not in args, "核对要读取或修改的图位")
                args[field] = names[key]
            if tool == "revise_visual":
                key = next((k for k, v in names.items() if v == args.get(field)), None)
                need(key, "找不到指定图位")
                if "replacement" in args:
                    args["replacement"] = _figure(args["replacement"])
        if tool in ("write", "illustrate"):
            need(not args.get("anchor"), "按顺序追加板书，已有段落可用原来的定点返修")
            check_text(args["markdown"])
            need("[[visual:" not in args["markdown"], "用 illustrate 插入图形")
        teacher.provider_calls = number
        teacher.begin_batch(1)
        result = teacher.invoke("write" if specialist is not None else tool, args, False)
        if result.get("error"):
            raise ValueError(
                f"第 {number} 步 {tool} 未提交，原稿保留。{result['error']} "
                f"{str(result.get('fields', ''))[:350]}"
            )
        if tool in ("write", "illustrate"):
            # Preserve exact source spelling, exercise wording, math and citation markers for guide.
            text = (text + "\n\n" + args["markdown"].strip()).strip()
        if specialist is not None:
            names[key], result = _native_figure(root, work, teacher, stage, key, specialist)
            stored.setdefault("visuals", {})[key] = specialist
            text += f"\n\n[[visual:{key}]]"
        elif tool in ("illustrate", "revise_visual"):
            blocks = [
                b["attrs"]
                for b in teacher.document.content_json["content"]
                if b["type"] == "interactiveVisualBlock"
            ]
            if tool == "illustrate":
                names[key] = blocks[-1]["componentId"]
                text += f"\n\n[[visual:{key}]]"
            (block,) = [b for b in blocks if b["componentId"] == names[key]]
            spec = load_spec(teacher, block["artifactHash"])
            stored.setdefault("visuals", {})[key] = spec.model_dump(
                mode="json", exclude_defaults=True
            )
            result = {"id": key, "title": spec.title, **oc.summary(spec.payload)}
        results.append(result)
    if writing:
        if task["source_display"]["mode"] != "all":
            review_text(text)
        need(set(MARK.findall(text)) == set(stored.get("visuals", {})), "核对图位")

        def checked():
            info, board, _, _ = render_board(root, work, task)

            # A rejected or omitted figure must not silently advance the board.
            def figures(doc):
                return [
                    v["attrs"]["artifactHash"]
                    for v in doc.content_json["content"]
                    if v["type"] == "interactiveVisualBlock"
                ]

            need(figures(teacher.document) == figures(board), "图形在保存时发生变化")
            return info["board_sha256"]

        check_current()
        version = _save_pair(stem, text, stored, checked)
    return {"board_sha256": version, "ids": list(names), "results": results}


def author(root, work, task, file, rules):
    need(
        (root / ".cache/interactive-visuals/components/oc-author.cjs").is_file(),
        "板书创作需要新版 Studio。运行 course.py setup，并核对 OPENCLASS_ROOT。",
    )
    with tempfile.TemporaryDirectory(prefix="course-board-") as tmp:
        # This entry point runs in its own short-lived CLI process.
        (Path(tmp) / "empty.env").touch()
        for key, leaf in {
            "DATABASE_PATH": "local.sqlite3",
            "ENV_FILE": "empty.env",
            "BOARD_ASSET_DIR": "assets",
            "UPLOAD_DIR": "uploads",
            "RIDOC_WORKSPACE_DIR": "courses",
            "RIDOC_REPOSITORY_DIR": "repositories",
            "LEARNING_SESSION_DIR": "sessions",
            "INTERACTIVE_ASSET_DIR": "visuals",
        }.items():
            os.environ["OPENCLASS_" + key] = str(Path(tmp) / leaf)
        os.environ["AI_USAGE_LOG_PATH"] = str(Path(tmp) / "usage")
        if rules:
            return _rules()
        import native
        import review
        from openclass_core.services.interface_locale import interface_locale_context
        from openclass_core.services.staged_board_assets import stage_board_assets

        request = parse(file) if file else {"calls": [{"tool": "read_board"}]}
        need(isinstance(request, dict), "板书命令应为 JSON 对象")
        locale = request.get("language", "zh")
        need(locale in ("zh", "zh-CN", "en", "fr"), "板书语言应为 zh、en 或 fr")
        with (
            review.exclusive(work / "authoring" / task["id"]),
            interface_locale_context("zh-CN" if locale == "zh" else locale),
            stage_board_assets(
                owner_user_id=native.OWNER, archive=SimpleNamespace(assets={})
            ) as stage,
        ):
            return _session(root, work, task, request, stage)
