"""One Markdown document, then ordered teacher turns. Optional questions live separately."""

from __future__ import annotations

import re

import workshop
from course import (
    MARK,
    check_text,
    filehash,
    fingerprint,
    labels,
    need,
    nonempty,
    parse,
    save,
)
from presets import expand
from teaching import DIALOGUE_VERSION, key


def _board(work, task):
    stem = work / "boards" / task["id"]
    source = stem.with_suffix(".md")
    need(source.is_file(), f"请先撰写 {source.name} 完整板书")
    text = source.read_text(encoding="utf-8-sig").strip()
    check_text(text)
    meta = stem.with_suffix(".json")
    data = parse(meta) if meta.is_file() else {}
    need(
        isinstance(data, dict)
        and data.keys() <= {"visuals", "citations", "teaching_level"},
        "核对板书附表字段",
    )
    if "teaching_level" in data:
        level = data["teaching_level"]
        need(
            type(level) is int and 1 <= level <= 6,
            "teaching_level 须为 1 至 6 的标题层级",
        )
    visuals = data.get("visuals", {})
    need(isinstance(visuals, dict), "visuals 应为对象")
    names = MARK.findall(text)
    need(
        len(names) == len(set(names)) and set(names) == visuals.keys(), "核对图位和组件"
    )
    need("[[visual:" not in MARK.sub("", text), "图位标记有误")
    assets = {}
    for name, visual in visuals.items():
        visual = visuals[name] = expand(visual)
        if "image" in visual:
            path = (work / visual["image"]).resolve()
            need(path.is_relative_to(work) and path.is_file(), "请使用本批次中的图片")
            assets[name] = filehash(path)
    return text, data, fingerprint([task["task_sha256"], text, data, assets])


def _units(text, title, teaching_level=None):
    # Reuse Studio's Markdown parser and its numbering-aware heading tree. As in
    # OpenClass heading_tree_leaf_units_v2, introductions travel with the first
    # substantive descendant. Retain the H1 and ALL leading text in the board.
    from openclass_core.services.board_heading_outline import (
        parse_board_heading_outline,
    )

    roots = parse_board_heading_outline(text)
    lines = text.splitlines()
    spans = []

    def visit(node):
        first = len(spans)
        # A heading inside a worked case can be a reading aid without
        # starting a new teaching turn. Its content stays inside the span.
        if teaching_level is None or node.markdown_level < teaching_level:
            for child in node.children:
                visit(child)
        if len(spans) > first:
            spans[first]["start"] = node.line_start
            spans[first]["first_heading"] = node.heading_order_index
        elif any(
            s.strip() for s in lines[node.heading_line_end : node.subtree_line_end]
        ):
            spans.append(
                {
                    "start": node.line_start,
                    "first_heading": node.heading_order_index,
                    "title": node.title,
                    "path": node.heading_path,
                }
            )

    for root in roots:
        visit(root)
    if not roots:
        spans.append(
            {"start": 0, "first_heading": None, "title": title, "path": [title]}
        )
    need(spans, "板书只有标题，补充正文后再讲解")
    spans[0]["start"] = 0
    for i, span in enumerate(spans):
        stop = spans[i + 1]["start"] if i + 1 < len(spans) else len(lines)
        body = "\n".join(lines[span["start"] : stop])
        span.update(unit=i + 1, end=stop, body=body, visuals=MARK.findall(body))
    return spans


def _check_emphasis(node):
    """Read rendered nodes. A math atom may have split a Markdown strong span."""
    parts = node.get("content", [])
    if any(c["type"] == "inlineMath" for c in parts):
        line = "".join(
            "\x00"
            if c["type"] == "inlineMath"
            else c.get("text", "")
            if c["type"] == "text"
            and not any(m["type"] == "code" for m in c.get("marks", []))
            else "\n"
            for c in parts
        )
        need(
            not re.search(r"\*\*[^*\n]*\x00[^*\n]*\*\*", line),
            f"板书中公式旁仍可见加粗符号。请把公式放在加粗范围之外，核查 {line.replace(chr(0), '〈公式〉')[:120]}",
        )
    for child in parts:
        _check_emphasis(child)


def render_board(root, work, task):
    """Use the same rendering and checks before and after board refinement."""
    import native
    from citations import review_text

    text, meta, digest = _board(work, task)
    if task["source_display"]["mode"] != "all":
        review_text(text)
    units = _units(text, task["title"].split(" #")[0], meta.get("teaching_level"))
    draft = {
        "sections": units,
        "_board_first": True,
        "visuals": meta.get("visuals", {}),
    }
    board, blobs, _ = native.prepare_board(root, work, task, draft)
    native.board_ranges(board, draft)
    _check_emphasis(board.content_json)
    data = {
        "id": task["id"],
        "board_sha256": digest,
        "units": units,
        "dialogue": DIALOGUE_VERSION,
    }
    return data, board, blobs, meta.get("visuals", {})


def guide(root, work, task):
    """Only the final board supplies the ordered excerpts for the dialogue."""
    from collections import Counter

    import native
    from teaching import normalized

    if workshop.active(work, task):
        workshop.preparation(work, task)
    data, board, blobs, visuals = render_board(root, work, task)
    if workshop.active(work, task):
        data["workshop"] = workshop.finish(work, task, data, visuals)
    data["guide_sha256"] = fingerprint(data)
    path = work / "guides" / (task["id"] + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    native.preview(path.with_suffix(".html"), blobs, board)
    save(path, data)
    # Offer only unique headings that the native locator can actually select.
    # These suggestions are outside the signed guide and never move an anchor.
    choices = {}
    blocks = board.content_json["content"]
    spans = native.board_ranges(
        board, {"sections": data["units"], "_board_first": True}
    )
    for unit, span in zip(data["units"], spans, strict=True):
        titles = {
            i: native.plain(blocks[i]).strip()
            for i in span
            if blocks[i]["type"] == "heading"
        }
        counts = Counter(normalized(t) for t in titles.values())
        valid = [
            t
            for i, t in titles.items()
            if i != span[0]
            and t
            and counts[normalized(t)] == 1
            and normalized(t) != normalized(unit["title"])
        ]
        if valid:
            choices[str(unit["unit"])] = valid
    return {
        "preview": str(path.with_suffix(".html")),
        "guide": str(path),
        "guide_sha256": data["guide_sha256"],
        "units": len(data["units"]),
        "start_at_choices": choices,
        **({"workshop": data["workshop"]} if "workshop" in data else {}),
        "formulas": len(native.document_formulas(board)),
        "visuals": len(visuals),
    }


def read(work, task, *, without_questions=False):
    """Bind scripts to the exact guide and board. No history is written here."""
    name = task["id"] + ".json"
    doc = parse(work / "lessons" / name)
    need(
        not {
            "_board_first",
            "_lecture_sha256",
            "_verified",
            "_question_review",
            "_dialogue",
            "_workshop",
        }.intersection(doc),
        "课稿不可写入内部编译字段",
    )
    if (
        "guide_sha256" not in doc
        and not (work / "boards" / (task["id"] + ".md")).exists()
    ):
        need(
            not (workshop.folder(work, task) / "preparation.json").exists(),
            "本课已进入备课流程，请完成板书、深化和 guide 后再交讲解",
        )
        need(not without_questions, "listen 适用于先完成板书的新课稿")
        need(not (work / "questions" / name).exists(), "旧课稿请保留原来内嵌的问答")
        return doc
    need(
        not {"sections", "questions", "followups", "visuals", "turns"}.intersection(
            doc
        ),
        "请按 guide 顺序写 lectures，图示归板书，追问另存",
    )
    need(
        doc.get("id", task["id"]) == task["id"]
        and doc.get("task_sha256", task["task_sha256"]) == task["task_sha256"],
        "课稿属于其他任务",
    )
    need(isinstance(doc.get("lectures"), list), "请先写完整主讲 lectures")
    path = work / "guides" / name
    need(path.is_file(), "请先运行 guide")
    text, meta, digest = _board(work, task)
    guide_data = parse(path)
    signature = guide_data.pop("guide_sha256")
    need(
        guide_data["board_sha256"] == digest and fingerprint(guide_data) == signature,
        "板书、任务或图示有变化，请重新运行 guide 并核对讲解",
    )
    need(doc.get("guide_sha256") == signature, "讲解与当前板书版本不符")
    # Old signed guides remain replayable with the exact prompt format they used.
    mode = guide_data.get("dialogue")
    need(mode in (None, "requests-v1", DIALOGUE_VERSION), "讲解格式不支持")
    if workshop.active(work, task) or "workshop" in guide_data:
        need(
            guide_data.get("workshop")
            == workshop.finish(work, task, guide_data, meta.get("visuals", {})),
            "备课或深化记录已更新，请重新 guide 并核对讲解",
        )
    sections = guide_data["units"]
    need("\n".join(s["body"] for s in sections) == text, "导读与板书不一致")
    cites = meta.get("citations", {})
    need(
        isinstance(cites, dict) and cites.keys() <= {str(s["unit"]) for s in sections},
        "板书出处应按实际讲解范围编号",
    )
    for s in sections:
        s.update(items=[], lectures=[], citations=cites.get(str(s["unit"]), []))
    prev = 0
    for entry in doc["lectures"]:
        u = entry.get("unit")
        need(
            type(u) is int and 1 <= u <= len(sections) and prev <= u <= prev + 1,
            "主讲必须按板书顺序逐项覆盖",
        )
        prev = u
        s = sections[u - 1]
        lead = {k: v for k, v in entry.items() if k != "unit"}
        labels(lead.get("items", []), f"第 {u} 项主讲")
        s["lectures"].append(lead)
        s["items"] = list(dict.fromkeys([*s["items"], *lead.get("items", [])]))
    need(prev == len(sections), "还有板书小节没有讲解")
    lecture_hash = fingerprint(doc)
    qpath = work / "questions" / name
    if qpath.is_file() and not without_questions:
        extra = parse(qpath)
        need(extra.get("lecture_sha256") == lecture_hash, "主讲改变后请重新判断追问")
        need(isinstance(extra.get("questions"), list), "questions 应为数组")
        prior = 0
        for q in extra["questions"]:
            u = q.get("unit")
            need(
                type(u) is int and 1 <= u <= len(sections) and prior <= u,
                "追问范围或次序有误",
            )
            prior = u
            need(
                nonempty(q.get("value"))
                and key(q["value"])
                and key(q["value"]) not in (key(q["ask"]), key(q["answer"])),
                "说明移除这一问会漏掉的具体误解、边界或迁移机会",
            )
            sections[u - 1].setdefault("followups", []).append(
                {k: v for k, v in q.items() if k != "unit"}
            )
    from verify import check

    verified = check(work, task, sections)
    return {
        **doc,
        **({"_verified": verified} if verified else {}),
        "id": task["id"],
        "task_sha256": task["task_sha256"],
        "sections": sections,
        "visuals": meta.get("visuals", {}),
        "_board_first": True,
        **({"_dialogue": True if mode == "requests-v1" else mode} if mode else {}),
        **({"_workshop": guide_data["workshop"]} if "workshop" in guide_data else {}),
        "_lecture_sha256": lecture_hash,
    }
