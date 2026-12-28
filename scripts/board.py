"""Content-addressed viewers and immutable reply anchors for freshly authored boards."""

import hashlib
import json
import struct
import subprocess
from functools import lru_cache
from pathlib import Path

from openclass_core.services.interactive_visuals.components import ComponentArtifact


@lru_cache(maxsize=4)
def viewer(root, engine):
    directory = root / ".cache/interactive-visuals"
    base = directory / "components"
    if engine in {"echarts", "mermaid", "markmap", "activity"}:
        files = {"script": (base / (engine + ".js")).read_bytes()}
        css = base / (engine + ".css")
        if css.is_file():
            files["style"] = css.read_bytes()
        return files
    if engine not in {"parameter", "quiz", "functions"}:
        raise ValueError(
            f"Unsupported authoring viewer {engine}. Use a documented viewer or an experiment."
        )
    build = """const fs=require('node:fs'),path=require('node:path');
    const src=path.resolve('packages/studio-ui/src/components/board-visuals');
    const result=require('esbuild').buildSync({stdin:{contents:fs.readFileSync(0,'utf8'),resolveDir:src},
        minify:true,format:'iife',target:'es2022',legalComments:'inline',bundle:true,write:false});
    process.stdout.write(result.outputFiles[0].contents);"""
    payload = subprocess.run(
        ["node", "-e", build],
        cwd=root,
        check=True,
        timeout=45,
        input=Path(__file__).with_name("viewer.js").read_bytes(),
        stdout=subprocess.PIPE,
    ).stdout
    if engine == "functions":
        payload = (directory / "jsxgraph.js").read_bytes() + b"\n;\n" + payload
    notice = (root / "LICENSE").read_bytes().replace(b"*/", b"* /")
    return {"script": b"/*\n" + notice + b"\n*/\n" + payload}


def build_component(root, spec):
    engine = spec.engine
    if engine == "json-render":
        from openclass_core.services.interactive_visuals import composition_author as oc
        from openclass_core.services.interactive_visuals.local_presentation import (
            local_runtime,
        )

        if spec.media or spec.datasets or not oc.is_oc(spec.payload):
            raise ValueError("Use Studio board elements with inline lesson data.")
        # Recheck even hand-edited sidecars. Ship the exact same viewer bytes as Studio.
        resources, build, validate, _ = local_runtime(None, None)
        data = spec.model_dump(mode="json")
        data["payload"] = oc.compile_payload(spec.payload, spec.title)
        return build(None, validate(data, None, None)), resources
    if engine == "activity":
        kind = spec.payload.get("kind")
        if kind == "quiz":
            engine = "quiz"
        elif kind != "calculator":
            raise ValueError("Supported activities: quiz and calculator.")
    if spec.media or spec.datasets:
        raise ValueError("Use explicit chart values and separate image blocks.")
    deps, blobs = {}, {}
    for name, body in viewer(root, engine).items():
        key = hashlib.sha256(body).hexdigest()
        deps[name] = key
        blobs[key] = body
    return ComponentArtifact(spec=spec, dependencies=deps), blobs


def _semantic(value):
    """Serialize the v1 typed Board anchor, excluding editor-only identifiers and defaults."""
    if isinstance(value, dict):
        keys = dict(value)
        if isinstance(keys.get("attrs"), dict):
            defaults = {"dir": "auto"}
            if value.get("type") in ("tableCell", "tableHeader"):
                defaults.update(colspan=1, rowspan=1)
            if value.get("type") == "heading":
                defaults["level"] = 1
            if value.get("type") == "orderedList":
                defaults["start"] = 1
            if value.get("type") in ("inlineMath", "blockMath"):
                defaults["evaluate"] = False
            attrs = {}
            for k, v in keys.pop("attrs").items():
                if k == "blockId" or v is None or v == "":
                    continue
                if k in defaults and type(v) is type(defaults[k]) and v == defaults[k]:
                    continue
                attrs[k] = v
            if attrs:
                keys["attrs"] = attrs
        return ["object", [[k, _semantic(keys[k])] for k in sorted(keys)]]
    if isinstance(value, list):
        return ["array", list(map(_semantic, value))]
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return ["bool", value]
    if isinstance(value, (int, float)):
        return ["number", struct.pack("!d", value).hex()]
    return ["string", value]


def _key(node):
    raw = json.dumps(_semantic(node), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def anchor(lesson_id, doc, paths, label):
    targets = []
    for path in paths:
        block = doc.content_json["content"][path[0]]
        targets.append(
            {
                "path": path,
                "kind": "node",
                "start": 0,
                "end": 0,
                "node_hash": _key(block),
                "block_id": block["attrs"]["blockId"],
            }
        )
    return {
        "version": 1,
        "lesson_id": lesson_id,
        "document_id": doc.id,
        "document_fingerprint": _key(doc.content_json),
        "label": label[:160],
        "targets": targets,
    }
