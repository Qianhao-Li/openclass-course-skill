"""Write only new local archives through OpenClass, then read back the actual retained work."""

from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

import review
import outline
import teaching
from board import anchor, build_component
from course import HERE, MARK, filehash, fingerprint, git, need, nonempty, parse, save
from openclass_core.services import ridoc_v3 as r
from openclass_core.services.interactive_visuals import (
    assets,
    component_view,
    components,
    runtime,
)
from openclass_core.services.interactive_visuals.export import embed_visuals
from openclass_core.services.interactive_visuals.models import (
    InteractiveVisualArtifact,
    PlannedInteractiveVisualSpec,
    VisualSource,
)
from openclass_core.services.interactive_visuals.offline import formula_resources
from openclass_core.services.interactive_visuals.validation import verify_artifact
from openclass_core.services.latex_validation import (
    document_formulas,
    validate_document_math,
)
from openclass_core.services.rich_document import (
    build_document,
    rebuild_document_from_content_json,
)
from openclass_core.services.ridoc_board_assets import read_embedded_board_asset
from openclass_core.services.ridoc_learning_sequence import (
    branch_replay,
    set_branch_sequence,
)
from PIL import Image

OWNER = "local-course-author"
MATH = re.compile(
    r"(?<!\\)\$\$(.+?)(?<!\\)\$\$|(?<![\\$])\$(?!\$)([^\n]+?)(?<!\\)\$(?!\$)|\\\((.+?)\\\)|\\\[(.+?)\\\]",
    re.S,
)
RAW = re.compile(
    r"\\(?:d?frac|sqrt|begin|end|mathrm|mathbf|text|left|right|times|cdot|theta|alpha|beta|sum|int|lim|vec|equiv|leq|geq|ce)\b|\$[^\n$]{1,300}\$"
)


def ident(prefix, *parts):
    return prefix + "_" + fingerprint(parts)[:24]


def math_tokens(s):
    s = re.sub(r"\\[dt]frac\b", r"\\frac", s.strip().rstrip("。，,.：:;；"))
    return tuple(re.findall(r"\\[A-Za-z]+|\\.|[^\s]", re.sub(r"\\[,;:! ]", " ", s)))


def audit_math(text, formulas, visible, label):
    text = re.sub(
        r"(?ms)^\x60{3}.*?^\x60{3}[ \t]*$|^~~~.*?^~~~[ \t]*$|\x60[^\x60\n]*\x60", "", text
    )
    expected = Counter(
        math_tokens(next(g for g in m.groups() if g is not None)) for m in MATH.finditer(text)
    )
    remaining = expected - Counter(map(math_tokens, formulas))
    need(not remaining, f"{label} 公式缺失或分组变化，请核对 {list(remaining)[:2]}")
    residue = RAW.search(visible)
    if residue:
        raise ValueError(f"{label} 可见公式源码 {residue[0][:90]}")


def plain(node):
    if node.get("type") == "codeBlock" or any(
        m.get("type") == "code" for m in node.get("marks", [])
    ):
        return ""
    return node.get("text", "") + "".join(plain(c) for c in node.get("content", []))


def node_json(root, argv, source):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in (
            "HOME",
            "PATH",
            "TMPDIR",
            "PLAYWRIGHT_BROWSERS_PATH",
            "OPENCLASS_TEST_CHROME_CHANNEL",
            "SYSTEMROOT",
        )
    }
    proc = subprocess.run(
        ["node", *map(str, argv)],
        cwd=root,
        input=source,
        text=True,
        capture_output=True,
        timeout=55,
        env=env,
        check=False,
    )
    need(proc.returncode == 0, "OpenClass Web 渲染异常 " + proc.stderr[-1150:])
    return json.loads(proc.stdout)


def experiment(data):
    spec = PlannedInteractiveVisualSpec.model_validate(data["spec"])
    evidence = {}
    if spec.formula_plot:
        from openclass_core.services.interactive_visuals.formula_rendering import (
            render_formula_plot,
        )

        artifact = render_formula_plot(
            spec, verifier=verify_artifact, interaction_evidence=evidence
        )
    else:
        if spec.dimension == "3d":
            from openclass_core.services.interactive_visuals.three_program import (
                ThreeSceneProgram,
                compile_source,
            )

            source = compile_source(ThreeSceneProgram.model_validate(data["source"]))
        else:
            source = VisualSource.model_validate(data["source"])
        runtime.validate_source(source)
        need(not source.image_ids, "实验中请用自绘场景，原图使用单独的图片块")
        artifact = InteractiveVisualArtifact(
            version="1.1",
            spec=spec,
            source=source,
            runtime_javascript=runtime.runtime_source(),
            runtime_css=runtime.runtime_styles(),
            vendor_javascript=runtime.vendor_source(spec.dimension),
        )
        artifact = verify_artifact(artifact, evidence_sink=evidence)
    return artifact, {"engine": "experiment", "notes": artifact.layout_notes, "evidence": evidence}


def visual(root, work, data, vid):
    if "image" in data:
        path = (work / data["image"]).resolve()
        need(
            path.is_relative_to(work) and nonempty(data["caption"]) and nonempty(data["credit"]),
            "需要批次内图片、图注与署名",
        )
        raw = path.read_bytes()
        with Image.open(io.BytesIO(raw)) as image:
            need(image.format in ("PNG", "JPEG", "WEBP"), "请使用 PNG、JPEG 或 WebP")
            w, h = image.size
            image.verify()
        digest = hashlib.sha256(raw).hexdigest()
        node = {
            "type": "resourceVisualBlock",
            "attrs": {
                "assetId": f"basset_{vid[-12:]}_{digest[:32]}",
                "kind": "image",
                "visualId": vid,
                # Private credit notes never bypass the selected section citations.
                "sourceTitle": "",
                "source": "",
                "caption": data["caption"],
                "originalAlt": data["caption"],
                "originalSrc": "",
                "originalInitiallyCollapsed": False,
                "recreationKind": "original",
                "recreationStatus": "original_only",
                "width": w,
                "height": h,
            },
        }
        return node, {digest: raw}, {"engine": "image"}
    blobs = {}
    if "spec" in data:
        artifact, report = experiment(data)
    else:
        data = dict(data)
        labels = data.pop("visible_labels", [])
        spec = components.ComponentSpec.model_validate(data)
        need(
            not labels
            or (
                spec.engine == "echarts"
                and isinstance(labels, list)
                and all(nonempty(v) for v in labels)
            ),
            "visible_labels 用于指定图上要读的字符串标签",
        )
        artifact, blobs = build_component(root, spec)
        report = {"engine": spec.engine, "visible_labels": labels}
    raw = assets.artifact_bytes(artifact)
    digest = hashlib.sha256(raw).hexdigest()
    blobs[digest] = raw
    node = {
        "type": "interactiveVisualBlock",
        "attrs": {
            "componentId": vid,
            "artifactHash": digest,
            "title": artifact.spec.title,
            "height": 560,
        },
    }
    return node, blobs, report


def retained_views(root, archive, board, stats):
    for node in board.content_json["content"]:
        attr = node.get("attrs", {})
        if node["type"] == "resourceVisualBlock":
            need(read_embedded_board_asset(archive, attr["assetId"], OWNER), "无法从课程重读图片")
        if node["type"] != "interactiveVisualBlock":
            continue
        h = attr["artifactHash"]
        art = assets.parse_artifact(archive.assets[h], h)
        if isinstance(art, components.ComponentArtifact):
            report = stats[attr["componentId"]]
            page_html = component_view.component_page(art, archive.assets.get)
            quiz = art.spec.engine == "activity" and art.spec.payload.get("kind") == "quiz"
            if quiz or art.spec.engine == "echarts":
                result = node_json(
                    root,
                    [HERE / "inspect.cjs"],
                    json.dumps(
                        {
                            "pageHTML": page_html,
                            "labels": report["visible_labels"],
                            "quiz": art.spec.payload["questions"] if quiz else None,
                            "narrow": os.environ.get("OPENCLASS_NARROW") == "1",
                        }
                    ),
                )
            else:
                result = node_json(
                    root,
                    ["scripts/board-component-preview.mjs", "--readout", "--presentation"],
                    page_html,
                )
            report.update(result)
            report["notes"] = (
                ["narrow_overflow"] if any(v["overflow"] for v in result["viewports"]) else []
            )
            if art.spec.engine == "parameter":
                need(
                    any(
                        i["from"] != i["to"]
                        and (i["before"] != i["after"] or i["geometry_changed"])
                        for i in result["interactions"]
                    ),
                    "参数拖动没有可见输出变化",
                )
            if art.spec.engine == "echarts":
                need(all(v["graphics"] > 0 for v in result["viewports"]), "图表无可见图形")


@dataclass
class Lesson:
    task: dict
    draft: dict
    board: object
    blobs: dict
    stats: dict

    def turns(self):
        for i, section in enumerate(self.draft["sections"]):
            for turn in section["turns"]:
                yield i, turn
        yield None, {**self.draft["closing"], "kind": "summary"}

    def ranges(self):
        starts = [
            n
            for n, block in enumerate(self.board.content_json["content"])
            if block["type"] == "heading" and block["attrs"].get("level") == 2
        ]
        need(len(starts) == len(self.draft["sections"]), "板书标题与讲解段数不符")
        return [
            list(range(a, b))
            for a, b in zip(starts, starts[1:] + [len(self.board.content_json["content"])])
        ]


def prepare(root, work, task, draft):
    md = "\n\n".join("## " + sec["title"] + "\n\n" + sec["body"] for sec in draft["sections"])
    doc = build_document(
        title=task["title"], content_text=md, document_id=ident("doc", task["batch"], task["id"])
    )
    content = deepcopy(doc.content_json)
    blobs, stats = {}, {}
    for i, node in enumerate(content["content"]):
        m = MARK.fullmatch(plain(node).strip())
        if m and node["type"] == "paragraph":
            key = m.group(1)
            vid = ident("visual", doc.id, key)
            node, files, stats[vid] = visual(root, work, draft["visuals"][key], vid)
            blobs.update(files)
            content["content"][i] = node
        node.setdefault("attrs", {})["blockId"] = ident("block", doc.id, i)
    need(len(stats) == len(draft.get("visuals", {})), "每个图位须单独成段，前后留空行")
    doc = rebuild_document_from_content_json(doc, content)
    need("[[visual:" not in doc.content_text, "残留图位")
    validate_document_math(doc)
    audit_math(
        md,
        [f[0] for f in document_formulas(doc)],
        "\n".join(plain(n) for n in doc.content_json["content"]),
        task["id"],
    )
    lesson = Lesson(task, draft, doc, blobs, stats)
    texts = [t[f] for _, t in lesson.turns() for f in ("ask", "answer")]
    chat = node_json(root, [HERE / "chat.cjs"], json.dumps(texts, ensure_ascii=False))
    for i, (s, result) in enumerate(zip(texts, chat, strict=True)):
        audit_math(
            s,
            result["formulas"],
            result["plain"],
            f"对话 {i // 2 + 1} " + ("回答" if i % 2 else "提问"),
        )
    return lesson, chat


def add_lesson(archive, lesson, when):
    task, draft = lesson.task, lesson.draft
    package = archive.package
    lid = ident("lesson", package.id, task["id"])
    docid = ident("doc", lid)
    doc = lesson.board.model_copy(update={"id": docid})
    empty = build_document(title=task["title"], content_text="", document_id=docid)
    before = r.store_document(archive.documents, empty)
    after = r.store_document(archive.documents, doc)
    archive.assets.update(lesson.blobs)
    refs = sorted(lesson.blobs)
    base = {"lesson_id": lid, "branch_name": "main", "created_at": when}
    ids = []

    def meta(nid, initial=False, references=None):
        md = {
            "node_provenance": {
                "method": "initial" if initial else "ai",
                "origin": {
                    "package_id": package.id,
                    "lesson_id": lid,
                    "node_id": nid,
                    "course_title": task["title"],
                },
                "models": [draft["model"]] if not initial and draft.get("model") else [],
            }
        }
        if not initial:
            md["authoring_mode"] = "external_authored"
            if references:
                md["source_references"] = references
        return md

    def append(node):
        archive.nodes[lid + "/" + node.id] = node
        ids.append(node.id)

    c0, change = ident("c0", lid), ident("c", lid, after)
    append(
        r.RidocDocumentNode(
            **base,
            id=c0,
            initial=True,
            source="initial",
            label="初始空白板书",
            transaction_id="initial:" + lid,
            action_id="initial:" + lid,
            after_document_ref=before,
            decision_metadata=meta(c0, True),
        )
    )
    append(
        r.RidocDocumentNode(
            **base,
            id=change,
            source="external_authored",
            label="导入完整板书",
            transaction_id=ident("tx", change),
            action_id=ident("action", change),
            parent_ids=[c0],
            resource_refs=refs,
            before_document_ref=before,
            after_document_ref=after,
            decision_metadata=meta(change, references=draft["_references"]),
            document_action={
                "version": 1,
                "scope": "document",
                "before_hash": before,
                "after_hash": after,
                "input_document_version": c0,
            },
        )
    )
    spans = lesson.ranges()
    for i, (index, t) in enumerate(lesson.turns()):
        mid = ident("m", lid, i, t)
        md = {
            **meta(mid, references=t["_references"]),
            "dialogue_kind": t.get("kind", "explain"),
            "user_message_origin": "authored_learning_prompt",
            "covered_section_ids": [] if index is None else [str(index + 1)],
        }
        if index is not None:
            span = spans[index]
            paths = [[i] for i in (span if len(span) <= 256 else span[:1])]
            loc = anchor(lid, doc, paths, draft["sections"][index]["title"])
            md["board_reply_location"] = loc
        append(
            r.RidocMessageNode(
                **base,
                id=mid,
                transaction_id=ident("tx", mid),
                parent_ids=[ids[-1]],
                user_message=t["ask"],
                assistant_message=t["answer"],
                assistant_source=teaching.source(draft, t),
                document_ref=after,
                resource_refs=refs,
                decision_metadata=md,
            )
        )
    package.lesson_order.append(lid)
    package.lessons[lid] = r.RidocLessonGraph(
        id=lid,
        title=task["title"],
        slug=task["id"],
        tags=task.get("tags", []),
        summary=draft["summary"],
        node_order=ids,
        branches={
            "main": r.RidocBranch(
                name="main", head_node_id=ids[-1], base_node_id=c0, creation_order=0
            )
        },
        current_branch="main",
        created_at=when,
        updated_at=when,
    )
    set_branch_sequence(archive, lid, "main", ids)


def replay(archive, lessons):
    need(len(archive.package.lesson_order) == len(lessons), "课数错误")
    for lid, lesson in zip(archive.package.lesson_order, lessons):
        graph = archive.package.lessons[lid]
        need(graph.tags == lesson.task.get("tags", []), "课节标签回读不一致")
        need((graph.slug, graph.title) == (lesson.task["id"], lesson.task["title"]), "课序错误")
        board = branch_replay(archive, lid)["document"]
        need(board.content_json == lesson.board.content_json, "回放板书不一致")
        turns = list(lesson.turns())
        need(len(graph.node_order) == len(turns) + 2, "历史条数错误")
        spans = lesson.ranges()
        for nid, references in zip(
            graph.node_order,
            [[], lesson.draft["_references"], *[t["_references"] for _, t in turns]],
            strict=True,
        ):
            saved = archive.nodes[lid + "/" + nid].decision_metadata
            need(saved.get("source_references", []) == references, "回放时的出处范围与选择不符")
        for nid, (idx, t) in zip(graph.node_order[2:], turns):
            m = archive.nodes[lid + "/" + nid]
            need(
                (m.user_message, m.assistant_message) == (t["ask"].strip(), t["answer"].strip()),
                "问答不一致",
            )
            need(
                m.assistant_source == teaching.source(lesson.draft, t)
                and m.decision_metadata.get("dialogue_kind") == t.get("kind", "explain")
                and m.decision_metadata.get("covered_section_ids")
                == ([] if idx is None else [str(idx + 1)])
                and m.decision_metadata.get("user_message_origin") == "authored_learning_prompt",
                "讲解、追问或总结与板书顺序不符",
            )
            if idx is not None:
                need(
                    m.decision_metadata["board_reply_location"]
                    == anchor(
                        lid,
                        board,
                        [[i] for i in (spans[idx] if len(spans[idx]) <= 256 else spans[idx][:1])],
                        lesson.draft["sections"][idx]["title"],
                    ),
                    "回放讲解丢失定位",
                )


def package(path, lessons, namespace, title, when, single=False, overview=""):
    archive = r.RidocArchiveV3(
        manifest={
            "spec_version": "3.2",
            "profile": r.RIDOC_V3_PROFILE,
            "media_type": r.RIDOC_V3_MEDIA_TYPE,
            "capabilities": {
                "playback": True,
                "continue": True,
                "fork": True,
                "merge": True,
                "runtime_state_embedded": False,
            },
            "lesson_order_customized": True,
        },
        package=r.RidocCoursePackageV3(
            id=ident("course", namespace),
            kind="standalone" if single else "course",
            tags=lessons[0].task.get("tags", []) if single else [],
            title=title,
            summary=lessons[0].draft["summary"] if single else overview,
            lesson_order=[],
            lessons={},
        ),
        nodes={},
        documents={},
    )
    for ls in lessons:
        add_lesson(archive, ls, when)
    from openclass_core.services.interactive_visuals.ridoc import (
        prepare_interactive_archive,
    )

    prepare_interactive_archive(archive)
    # Include the checksum member in both capacity limits before opening a volume.
    entries = r._content_entries(archive)
    revision, files = r._revision(entries)
    checksums = r.canonical_json_bytes(
        {"algorithm": "sha256", "revision": revision, "files": files}
    )
    if (
        len(entries) + 1 > r.RIDOC_V3_MAX_ENTRIES
        or sum(map(len, entries.values())) + len(checksums) > r.RIDOC_V3_MAX_EXPANDED_BYTES
    ):
        raise OverflowError("超出原生课包容量")
    del entries, files, checksums
    try:
        r.write_ridoc_v3(archive, path)
    except r.RidocV3Error as e:
        if "size limit" in str(e):
            raise OverflowError(str(e)) from e
        raise
    restored = r.read_ridoc_v3(path)
    need(
        restored.package == archive.package
        and restored.assets == archive.assets
        and restored.documents == archive.documents
        and restored.nodes == archive.nodes,
        "课程回读与写入不一致",
    )
    replay(restored, lessons)
    return restored


def preview(path, archive, doc, chat, lesson):
    def add_image(match):
        record, raw = read_embedded_board_asset(archive, match[1], OWNER)
        return (
            match[0]
            + f'<img alt="板书插图" src="data:{record.mime_type};base64,{base64.b64encode(raw).decode()}">'
        )

    content = re.sub(
        r'<section\b[^>]*data-board-asset-id="([^"]+)"[^>]*>', add_image, doc.content_html
    )
    board = embed_visuals(content, doc, archive)
    lead_first = lesson.draft.get("_lecture_first")
    lang = teaching.language(lesson.draft) if lead_first else "zh"
    heading, follow_label, _ = teaching.LABELS[lang]
    parts = []
    for i, (_, turn) in enumerate(lesson.turns()):
        prompt, answer = chat[i * 2]["html"], chat[i * 2 + 1]["html"]
        if lead_first and turn["kind"] != "followup":
            parts.append(
                f'<section data-teaching="{turn["kind"]}"><div class="cue" role="heading" aria-level="3">'
                f"{prompt}</div>{answer}</section>"
            )
        else:
            label = f'<span class="tag">{follow_label}</span>' if lead_first else ""
            parts.append(f"<details><summary>{label}{prompt}</summary>{answer}</details>")
    turns = "".join(parts)
    style, script = (
        formula_resources()
        if document_formulas(doc) or any(t["formulas"] for t in chat)
        else ("", "")
    )
    title = html.escape(doc.title)
    path.write_text(
        f"""<!doctype html><html lang="{lang}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>{style}
<style>
*{{box-sizing:border-box}}body{{font:17px/1.8 -apple-system,"PingFang SC",sans-serif;color:#172d3a;margin:0;background:#f5f7f8}}
main{{max-width:890px;background:white;margin:0 auto;padding:clamp(16px,5vw,54px)}}
header{{letter-spacing:.08em;font-size:14px;color:#18675a;font-weight:600}}
h1,h2,h3{{line-height:1.45}}h1{{font-size:1.85em}}h2{{font-size:1.32em;border-top:1px solid #d9e1e5;padding-top:1em;margin-top:1.5em}}
h3{{font-size:1.05em;color:#175c56}}p,li,summary{{overflow-wrap:anywhere}}pre,.katex-display{{overflow-x:auto}}
img{{max-width:100%;height:auto}}figure{{margin:1.4em 0}}figcaption{{font-size:.9em;color:#49606a}}
table{{border-collapse:collapse;display:block;overflow:auto}}td p,th p{{margin:0}}.openclass-visual-print{{display:none}}@media print{{iframe{{display:none}}.openclass-visual-print{{display:block}}}}th,td{{border:1px solid #d4dfe1;padding:.36em .8em}}th{{background:#eef5f4}}
.cue{{font-weight:650;color:#175c56;margin:1.7em 0 .5em}}.cue p{{margin:0}}
.tag{{font-size:.8em;border:1px solid #b5d9d5;padding:.2em .5em;border-radius:.4em;margin-right:.65em}}
details{{padding:12px 0;border-bottom:1px solid #dce5e4}}summary{{color:#075f59;cursor:pointer;font-weight:550}}
summary p{{display:inline}}.katex{{font-size:1.09em}}blockquote{{margin:1em 0;padding:.1em 1em;background:#eef7f6;border-left:3px solid #278073}}
</style><script>
window.addEventListener("message", event => {{
  const data = event.data;
  if (data?.type !== "layout" || !Number.isFinite(data.height)) return;
  for (const frame of document.querySelectorAll("iframe[sandbox]")) {{
    if (frame.contentWindow === event.source) {{
      frame.style.height = Math.max(100, Math.min(3600, Math.ceil(data.height) + 4)) + "px";
      break;
    }}
  }}
}});
</script><main><header>OpenClass　/　课节预览</header><h1>{title}</h1>{board}<h2>{heading}</h2>{turns}</main>
{script}<script>for(const el of document.querySelectorAll('[data-type="inline-math"],[data-type="block-math"]')){{
katex.render(el.dataset.latex,el,{{displayMode:el.dataset.type==="block-math",throwOnError:true,trust:false,strict:"ignore"}})}}</script></html>""",
        encoding="utf-8",
    )


def checked(root, work, inv, task, draft, code, plan, reuse_approved):
    key = task["id"]
    dest = work / "checks" / key
    dest.mkdir(exist_ok=True, parents=True)
    path, receipt, html_path = dest / "lesson.ridoc", dest / "check.json", dest / "preview.html"
    review_input = review.stamp(work, task, plan)
    stamp = fingerprint([code, task["task_sha256"], draft, review_input])
    if path.is_file() and receipt.is_file():
        saved = parse(receipt)
        if (
            (saved["input"] == stamp or reuse_approved)
            and saved["sha256"] == filehash(path)
            and saved.get("review_input") == review_input
            and html_path.is_file()
            and saved.get("preview") == filehash(html_path)
        ):
            archive = r.read_ridoc_v3(path)
            board = branch_replay(archive, archive.package.lesson_order[0])["document"]
            lesson = Lesson(task, draft, board, archive.assets, saved["visuals"])
            replay(archive, [lesson])
            return lesson, path, saved
    lesson, chat = prepare(root, work, task, draft)
    restored = package(
        path, [lesson], inv["batch"] + "/single/" + key, task["title"], inv["created_at"], True
    )
    doc = branch_replay(restored, restored.package.lesson_order[0])["document"]
    retained_views(root, restored, doc, lesson.stats)
    info = {
        "input": stamp,
        "review_input": review_input,
        "sha256": filehash(path),
        "version": restored.manifest["spec_version"],
        "board_math": len(document_formulas(doc)),
        "chat_math": sum(len(t["formulas"]) for t in chat),
        "visuals": lesson.stats,
    }
    preview(html_path, restored, doc, chat, lesson)
    info["preview"] = filehash(html_path)
    save(receipt, info)
    return lesson, path, info


def delivery_part(stage, work, lessons, ns, title, when, volumes, overview, tag=""):
    name = (
        "课程包"
        if not tag
        else f"课程包-{lessons[0].task['order']:03d}-{lessons[-1].task['order']:03d}"
    )
    path = work / (name + ".ridoc")
    try:
        archive = package(
            path,
            lessons,
            ns + tag,
            title if not tag else title + " · " + name[4:],
            when,
            overview=overview,
        )
    except OverflowError:
        if len(lessons) < 2:
            raise
        mid = len(lessons) // 2
        for i, chunk in enumerate([lessons[:mid], lessons[mid:]]):
            delivery_part(stage, work, chunk, ns, title, when, volumes, overview, tag + str(i))
        return
    shutil.copyfile(path, stage / path.name)
    need(filehash(stage / path.name) == filehash(path), "总包复制失败")
    volumes.append(
        {
            "file": path.name,
            "sha256": filehash(path),
            "bytes": path.stat().st_size,
            "version": archive.manifest["spec_version"],
            "revision": archive.revision.value,
            "package_id": archive.package.id,
            "lessons": [ls.task["id"] for ls in lessons],
            "lesson_ids": archive.package.lesson_order,
        }
    )


def deliver(root, work, args, inv, plan, ready, failures):
    commit = git(root, "rev-parse", "HEAD")
    code = [
        commit,
        os.environ.get("OPENCLASS_NARROW"),
        *(
            filehash(HERE / f)
            for f in (
                "native.py",
                "chat.cjs",
                "inspect.cjs",
                "course.py",
                "viewer.js",
                "board.py",
                "citations.py",
                "teaching.py",
                "review.py",
                "publication.py",
            )
        ),
    ]
    if not commit or git(root, "status", "--porcelain", "--untracked-files=no"):
        code.append(os.urandom(16).hex())
    if args.cmd == "build":
        output = args.output.resolve()
        need(not output.exists(), "请使用新的输出子目录，已存在的版本会保留")
    lessons, details, files = [], [], []
    available = set()
    shared_blobs = {}
    for task, draft in ready:
        key = task["id"]
        try:
            if args.cmd == "build":
                if "design" in task:
                    need(set(task["design"]["requires"]) <= available, "缺已审阅的先修课")
                review.require_pass(work, task, plan)
            lesson, path, info = checked(
                root, work, inv, task, draft, code, plan, args.cmd == "build"
            )
            if args.cmd == "build":
                review.require_pass(work, task, plan)
            report = {
                "order": task["order"],
                "id": key,
                "title": task["title"],
                "tags": task.get("tags", []),
                "items": len(task["items"]),
                "sections": len(draft["sections"]),
                "teaching_style": teaching.STYLE if draft.get("_lecture_first") else "legacy",
                "lectures": sum(t.get("kind", "explain") == "explain" for _, t in lesson.turns()),
                "package": task.get("package", "all"),
                "turns": sum(1 for _ in lesson.turns()),
                "script": [
                    "C0",
                    "C",
                    *["M." + t.get("kind", "explain") for _, t in lesson.turns()],
                ],
                "followups": sum(t.get("kind") == "followup" for _, t in lesson.turns()),
                "visuals": [v["engine"] for v in lesson.stats.values()],
                "notes": [note for v in lesson.stats.values() for note in v.get("notes", [])],
                **{k: info[k] for k in ("sha256", "version", "board_math", "chat_math")},
            }
            lesson.blobs = {h: shared_blobs.setdefault(h, blob) for h, blob in lesson.blobs.items()}
            lessons.append(lesson)
            details.append(report)
            files.append(path)
            available.add(key)
            print(f"{key} 校验完成", file=sys.stderr, flush=True)
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RuntimeError,
            OSError,
            IndexError,
            OverflowError,
            subprocess.SubprocessError,
        ) as exc:
            failures[key] = (type(exc).__name__ + " " + str(getattr(exc, "detail", exc)))[:1400]
            print(key, failures[key], file=sys.stderr)
    save(work / "last-run.json", {"commit": commit, "passed": details, "remaining": failures})
    if not lessons or (failures and not getattr(args, "partial", False)):
        raise ValueError(f"未通过 {list(failures)}，详见 {work / 'last-run.json'}")
    if args.cmd in ("check", "review"):
        return {
            "passed": len(lessons),
            "preview": str(work / "checks" / "<id>" / "preview.html"),
            "notes": {d["id"]: d["notes"] for d in details if d["notes"]},
        }
    partial = bool(failures or plan.get("unresolved"))
    title = plan["title"] + ("（进度版）" if partial else "")
    ns = inv["batch"] + ("/progress" if partial else "/course")
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(dir=output.parent) as tmp,
        tempfile.TemporaryDirectory(dir=work) as intermediate,
    ):
        stage = Path(tmp) / "delivery"
        (stage / "逐课").mkdir(parents=True)
        for row, file, lesson in zip(details, files, lessons, strict=True):
            outline.export_one(stage, work, lesson.task, row, file)
        volumes = []
        if plan.get("mode") == "separate":
            for group, group_title in plan["packages"].items():
                group_lessons = [ls for ls in lessons if ls.task["package"] == group]
                if not group_lessons:
                    continue
                group_stage = stage / "分包" / group
                group_stage.mkdir(parents=True)
                sub = []
                delivery_part(
                    group_stage,
                    Path(intermediate),
                    group_lessons,
                    ns + "/" + group,
                    group_title + ("（进度版）" if failures else ""),
                    inv["created_at"],
                    sub,
                    plan.get("overview", ""),
                )
                for volume in sub:
                    volumes.append(
                        {**volume, "file": f"分包/{group}/" + volume["file"], "title": group_title}
                    )
        else:
            delivery_part(
                stage,
                Path(intermediate),
                lessons,
                ns,
                title,
                inv["created_at"],
                volumes,
                plan.get("overview", ""),
            )
        agenda = outline.index(stage, plan, title, details, volumes) if plan.get("chapters") else {}
        save(
            stage / "课程目录.json",
            {
                **agenda,
                "title": title,
                "reader_commit": commit,
                "mode": plan.get("mode", "manual"),
                "purpose": args.purpose,
                "packages": volumes,
                "lessons": details,
                "remaining": list(failures),
            },
        )
        lines = [
            title,
            "",
            f"共 {len(lessons)} 课，{sum(d['turns'] for d in details)} 轮预制教学。",
            "登录 https://open-classes.com/ ，在个人主页「项目」选择「上传 .ridoc」，导入下列总包。也可以在本地 OpenClass Studio 导入。",
            "总包和逐课文件任选一种，重复导入会产生副本。每一节包含板书与按学习顺序排列的讲解、追问与总结。",
            "课程格式 https://github.com/Qianhao-Li/agent-package-spec/tree/main/profiles/openclass.lesson",
            *[(v.get("title", "") + "  " + v["file"]).strip() for v in volumes],
            "",
        ]
        lines += [
            f"{d['order']:03d}  {plan.get('packages', {}).get(d['package'], '')}  {d['title']}    {d['lectures']} 段主讲，{d['followups']} 次追问，1 次总结"
            for d in details
        ]
        if failures:
            lines += ["", "尚未收录 " + "、".join(failures)]
        if not agenda:
            (stage / "课程目录.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        guide = [
            title,
            "",
            plan.get("overview")
            or "按目录逐课学习。顺着板书听老师讲解。遇到学生追问，先试着回答，再核对老师的解答。",
            "",
            "打开课程",
            "登录 https://open-classes.com/ ，进入个人主页「项目」，选择「上传 .ridoc」。",
            "也可使用本地 OpenClass Studio 导入。总包与逐课文件任选一种。",
            "",
            "学习顺序",
            "每节课先建立初始板书 C0，再保存完整板书 C，之后按顺序阅读教学事件 M。",
            "先读每项主讲，再读本项的预设追问与解答，最后回顾全课。右侧板书可随时对照。操作图形时先看初态，再改变一个条件观察结果。",
            "",
        ]
        if agenda:
            guide += ["双击「学习路线.html」可按模块浏览，先修课和自检要求见课程目录。", ""]
            if agenda["unresolved_count"]:
                guide.append(f"进度版，仍有 {agenda['unresolved_count']} 道题待核实。")
        last_chapter = None
        for row, ls in zip(details, lessons):
            if "chapter" in row and row["chapter"] != last_chapter:
                last_chapter = row["chapter"]
                guide += ["", last_chapter]
            group_name = plan.get("packages", {}).get(row["package"])
            guide += [
                (group_name + " · " if group_name else "") + row["title"],
                ls.draft["summary"],
            ]
            for i, section in enumerate(ls.draft["sections"], 1):
                count = sum(t.get("kind") == "followup" for t in section["turns"])
                guide.append(
                    f"  {i}. {section['title']}（{len(section['turns']) - count} 段主讲，{count} 次追问）"
                )
            guide += ["  " + ls.draft["closing"]["ask"], ""]
        if failures:
            guide += ["进度版，缺少 " + "、".join(failures), ""]
        guide += [
            "课程事件与文件格式",
            "https://github.com/Qianhao-Li/agent-package-spec/blob/main/profiles/openclass.lesson/course-scripts.md",
        ]
        (stage / "课程说明.txt").write_text("\n".join(guide) + "\n", encoding="utf-8")
        need(not output.exists(), "目标已存在")
        stage.rename(output)
    return {
        "output": str(output),
        "lessons": len(lessons),
        "packages": len(volumes),
        "remaining": list(failures),
        "deferred_questions": list(plan.get("unresolved", {})),
        "notes": {d["id"]: d["notes"] for d in details if d["notes"]},
    }
