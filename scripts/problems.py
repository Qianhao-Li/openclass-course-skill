"""Candidate extraction and a bounded, resumable question ledger for a single batch."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from course import ID, fingerprint, labels, need, nonempty, parse, save

PAPER_TYPES = {
    ".pdf",
    ".txt",
    ".md",
    ".docx",
    ".json",
    ".jsonl",
    ".csv",
    ".tsv",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
}
NUMBER = re.compile(
    r"^\s*(?:#{1,5}\s*)?(?:\*\*)?(?:第\s*\d{1,4}\s*题|(?:question|problem|题)\s*\d{1,4}\b|\d{1,4}\s*(?:[、．。]|\.(?!\d)|[)）]))",
    re.I,
)
USES = {"auto", "example", "practice", "transfer", "exam", "defer", "exclude", "duplicate"}


def papers(paths, work):
    """Expand only explicitly selected paper collections. Do not traverse authoring outputs."""
    import structure

    for raw in paths:
        if str(raw).startswith("https://") or not Path(raw).is_dir():
            yield raw
            continue
        root = Path(raw).resolve()
        need(root != work, "请将题卷和批次目录分开")
        import os

        names = []
        for folder, dirs, files in os.walk(root, followlinks=False):
            parent = Path(folder)
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".")
                and d not in structure.SKIP
                and not (parent / d).is_symlink()
                and parent / d != work
            ]
            for f in files:
                path = parent / f
                if (
                    not f.startswith(".")
                    and path.suffix.lower() in PAPER_TYPES
                    and not path.is_symlink()
                    and path.is_file()
                ):
                    names.append(path)
        need(names, "未找到可读取的试卷或题目文件")
        yield from sorted(names, key=lambda p: structure.natural(str(p)))


def lines_to_questions(lines):
    block, first, last = [], None, None
    for line, loc in lines:
        if NUMBER.match(line):
            if block:
                yield "\n".join(block).strip(), first, last
            block, first = [], loc
        if first is not None and line.strip():
            block.append(line.strip())
            last = loc
    if block:
        yield "\n".join(block).strip(), first, last


def candidates(path):
    ext = path.suffix.lower()
    if ext in {".json", ".jsonl", ".csv", ".tsv"}:
        with path.open(encoding="utf-8-sig", newline="") as inp:
            if ext == ".json":
                data = json.load(inp)
                data = data.get("questions") if isinstance(data, dict) else data
                need(isinstance(data, list), "需要题目数组")
                rows = enumerate(data, 1)
            elif ext == ".jsonl":
                rows = ((n, json.loads(line)) for n, line in enumerate(inp, 1) if line.strip())
            else:
                rows = enumerate(csv.DictReader(inp, delimiter="," if ext == ".csv" else "\t"), 1)
            for n, row in rows:
                if isinstance(row, str):
                    row = {"question": row}
                need(isinstance(row, dict), "请核对表头")
                prompt = next(
                    (
                        str(row[k]).strip()
                        for k in ("prompt", "question", "statement", "题干", "题目")
                        if nonempty(row.get(k))
                    ),
                    "",
                )
                need(prompt, "请核对题干列")
                hint = next(
                    (
                        row[k]
                        for k in ("answer", "solution", "答案", "解析")
                        if nonempty(row.get(k))
                    ),
                    None,
                )
                yield {
                    "prompt": prompt,
                    "loc": f"{ext[1:]} #{n}",
                    **({"provided": hint} if hint else {}),
                }
        return

    def text_lines():
        if ext in {".txt", ".md"}:
            with path.open(encoding="utf-8-sig") as reader:
                for n, row in enumerate(reader, 1):
                    yield row, n
        elif ext == ".pdf":
            import pypdfium2 as pdf

            with pdf.PdfDocument(path) as doc:
                for n in range(len(doc)):
                    page = doc[n]
                    text = page.get_textpage().get_text_bounded()
                    page.close()
                    for line in text.splitlines():
                        yield line, n + 1
        elif ext == ".docx":
            import zipfile
            from xml.etree import ElementTree as ET

            with zipfile.ZipFile(path) as z:
                root = ET.fromstring(z.read("word/document.xml"))
                for n, p in enumerate(root.iterfind(".//{*}p"), 1):
                    yield "".join(t.text or "" for t in p.iterfind(".//{*}t")), n

    for prompt, start, end in lines_to_questions(text_lines()):
        unit = {".docx": "段落", ".pdf": "PDF"}.get(ext, "L")
        yield {
            "prompt": prompt,
            "loc": f"{unit} {start}–{end}",
            **({"pages": list(range(start, end + 1))} if ext == ".pdf" else {}),
        }


def seed(work, inventory):
    path = work / "problems.json"
    if path.exists():
        return
    rows, notes, seen = [], {}, {}
    for sid, src in inventory["files"].items():
        try:
            found = list(candidates(Path(src["path"])))
        except (ValueError, UnicodeError, OSError, KeyError, csv.Error) as e:
            found = []
            notes[sid] = type(e).__name__
        if not found:
            notes[sid] = "请直接核读原件，补题号、页段与题干，或指定为答案、参考资料。"
        for n, row in enumerate(found, 1):
            uid = f"{sid}q{n}"
            digest = fingerprint(" ".join(NUMBER.sub("", row["prompt"], count=1).split()))
            rows.append(
                {
                    "id": uid,
                    "source": sid,
                    **row,
                    **({"similar": seen[digest]} if digest in seen else {}),
                }
            )
            seen.setdefault(digest, uid)
    save(
        work / "candidates.json",
        {"batch": inventory["batch"], "sources": {q["id"]: q["source"] for q in rows}},
    )
    save(path, {"batch": inventory["batch"], "notes": notes, "questions": rows})


def load(work, inventory, roles):
    bank = parse(work / "problems.json")
    need(
        bank["batch"] == inventory["batch"] and isinstance(bank["questions"], list),
        "题单与批次不匹配",
    )
    result = {}
    for row in bank["questions"]:
        sid = row["source"]
        need(sid in roles, "未知题卷")
        if roles[sid] not in {"main", "practice"}:
            continue
        key = row["id"]
        need(ID.fullmatch(key) and key not in result, "题目 ID 无效或重复")
        need(row.get("use", "auto") in USES, key + " 题目用途无效")
        result[key] = row
    scanned = parse(work / "candidates.json")
    need(scanned["batch"] == inventory["batch"], "题目候选批次不一致")
    for key, sid in scanned["sources"].items():
        if roles[sid] in {"main", "practice"}:
            need(
                key in result and result[key]["source"] == sid,
                key + " 缺原记录，误识别请标记 exclude 并说明",
            )
    return result


def incomplete(row):
    mode = row.get("use", "auto")
    if mode in ("exclude", "defer", "duplicate"):
        return not nonempty(row.get("reason")) or (
            mode == "duplicate" and not nonempty(row.get("duplicate_of"))
        )
    if not all(nonempty(row.get(k)) for k in ("prompt", "loc", "cue", "trap")):
        return True
    if (
        not labels(row.get("skills", []), row["id"])
        or type(row.get("difficulty")) != int
        or not 1 <= row["difficulty"] <= 5
    ):
        return True
    solutions = row.get("solutions")
    return not (
        isinstance(solutions, list)
        and solutions
        and all(
            isinstance(s, dict)
            and all(nonempty(s.get(k)) for k in ("method", "idea", "answer", "verify"))
            for s in solutions
        )
    )


def queue(work, inventory, limit=None):
    decision = parse(work / "intent.json")
    roles = {k: decision.get("roles", {}).get(k, "main") for k in inventory["files"]}
    bank = load(work, inventory, roles)
    size = limit if limit is not None else decision.get("batch_size", 12)
    need(type(size) == int and size > 0, "每批题量应为正整数")
    todo = [k for k, r in bank.items() if incomplete(r)]
    sources = {r["source"] for r in bank.values()}
    return {
        "count": len(bank),
        "pending": len(todo),
        "next": todo[:size],
        "sources_to_read": [
            k
            for k, v in roles.items()
            if v in {"main", "practice"}
            and (k not in sources or k not in decision.get("reviewed", []))
        ],
        "deferred": [k for k, r in bank.items() if r.get("use") == "defer"],
        "similar": [
            [k, r["similar"]]
            for k, r in bank.items()
            if r.get("similar") in bank and r.get("use") != "duplicate"
        ],
    }
