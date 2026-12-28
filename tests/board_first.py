"""Exercise ordinary document-first teaching, article preservation and ordering."""

import json
import re
from hashlib import sha256
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from planning import arrange, get, put, run
from review_fixture import deepened, prepared, request, submit_inventory

ZH = ("开始讲第一节", "继续讲下一节", "请总结这节课")
EN = ("Start the first section.", "Continue to the next section.", "Please summarize this lesson.")
FR = ("Commence la première section.", "Passe à la section suivante.", "Résume cette leçon.")


def assert_preview(html, expected):
    """Compare every pair in reading order, including repeated continuation prompts."""

    def plain(message):
        return unescape(re.sub(r"<[^>]+>", "", message)).strip()

    exchanges = re.findall(
        r'<section data-teaching="([^"]+)" class="exchange">(.*?)</section>', html, re.S
    )
    assert (
        html.count('<div data-role="user">')
        == html.count('<div data-role="assistant">')
        == len(expected)
    )
    actual = []
    for kind, body in exchanges:
        (user, prompt), (teacher, answer) = re.findall(
            r'<div data-role="([^"]+)">.*?</span>(.*?)</div>', body, re.S
        )
        assert (user, teacher) == ("user", "assistant")
        actual.append((kind, plain(prompt), plain(answer)))
    assert actual == expected, actual


def assert_history(arc, graph, expected):
    ids = graph["branches"]["main"]["learning_node_ids"]
    nodes = [json.loads(arc.read(f"nodes/{graph['id']}/{i}.json")) for i in ids]
    assert [x["kind"] for x in nodes] == ["C", "C"] + ["M"] * len(expected)
    assert [n["parent_ids"] for n in nodes[1:]] == [[nid] for nid in ids[:-1]]
    assert all(x["assistant_source"] == "external_authored" for x in nodes[2:])
    assert all(
        x["decision_metadata"]["user_message_origin"] == "authored_learning_prompt"
        for x in nodes[2:]
    )
    actual = [
        (n["decision_metadata"]["dialogue_kind"], n["user_message"], n["assistant_message"])
        for n in nodes[2:]
    ]
    assert actual == expected, actual
    return nodes


def check_v1(w, draft):
    # Recreate an existing signed guide, including its original request wording.
    path = w / "guides/short.json"
    current = get(path)
    old = {**current, "dialogue": "requests-v1"}
    del old["guide_sha256"]
    old["guide_sha256"] = sha256(
        json.dumps(old, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    put(path, old)
    put(w / "lessons/short.json", {**draft, "guide_sha256": old["guide_sha256"]})
    run("check", w, "short")
    assert get(w / "last-run.json")["passed"][0]["dialogue"] == "requests-v1"
    expected = [
        ("explain", lead["request"], lead["text"]) for lead in draft["lectures"]
    ] + [("summary", draft["closing"]["request"], draft["closing"]["text"])]
    assert_preview((w / "checks/short/preview.html").read_text(), expected)
    with ZipFile(w / "checks/short/lesson.ridoc") as arc:
        pkg = json.loads(arc.read("package.json"))
        assert_history(arc, pkg["lessons"][pkg["lesson_order"][0]], expected)
    put(path, current)
    put(w / "lessons/short.json", draft)


def exercise(root):
    w = root / "batch"
    src = root / "source.md"
    put(src, "# Field journal\n## Method\nNotes on sampling.\n## Check\nRecord uncertainty.")
    run(
        "discover",
        w,
        "--purpose",
        "personal",
        src,
        "--brief",
        "Teach a method with a field example.",
    )
    assert (
        arrange(
            w,
            units={
                "s1": [{"title": "Method", "loc": "para 1"}, {"title": "Caution", "loc": "para 2"}]
            },
            lessons=[
                {
                    "id": "field",
                    "number": "02.07",
                    "chapter": "02 Field work",
                    "title": "Sampling",
                    "units": ["s1.u1"],
                    "items": ["setup", "case"],
                },
                {
                    "id": "short",
                    "number": "03.01",
                    "chapter": "03 Judgement",
                    "title": "Limits",
                    "units": ["s1.u2"],
                    "items": ["limits"],
                },
            ],
        )["lessons"]
        == 2
    )
    prepared(w, "field")
    prepared(w, "short")
    board = """# Counting observations

First mark the start of the transect.

## In the field

Count individuals once.

### Method

| Site | Count |
|---|---|
| A | 2 |
| B | 4 |

### Example

$$
2+4=6
$$

## At home

### Method

```python
# a code comment is not a board heading
print(2 + 4)
```"""
    put(w / "boards/short.md", "因 $3e>0$，**解得 $a=-1$**。")
    run("guide", w, "short", code=2)
    put(w / "boards/short.md", "**Result** $n=1$. One sampling day gives one observation.")
    deepened(w, "short", "One sampling day")
    brief = run("guide", w, "short")
    assert brief["units"] == 1
    assert get(w / "guides/short.json")["dialogue"] == "requests-v2"
    assert "One sampling day" in Path(brief["preview"]).read_text()
    assert "data-teaching=" not in Path(brief["preview"]).read_text()
    short = {
        "guide_sha256": brief["guide_sha256"],
        "summary": "Étudier les limites.",
        "teaching_language": "fr",
        "lectures": [
            {
                "unit": 1,
                "request": "Combien de jours a-t-on observés ?",
                "items": ["limits"],
                "text": "Une seule journée a été observée.",
            },
            {
                "unit": 1,
                "request": "Explique les limites.",
                "items": ["limits"],
                "text": "On ignore ce qui se passe les autres jours.",
            },
        ],
        "closing": {
            "request": "Que faut-il retenir ?",
            "text": "Précise la durée de ton observation.",
        },
    }
    check_v1(w, short)
    run("listen", w, "short")
    put(w / "boards/field.md", board)
    aux = w / "boards/field.json"
    for invalid_level in (False, 0, 7, 2.5):
        put(aux, {"teaching_level": invalid_level})
        run("guide", w, "field", code=2)
    put(aux, {"teaching_level": 2})
    deepened(w, "field", "Count individuals once.")
    grouped_guide = run("guide", w, "field")
    assert grouped_guide["units"] == 2
    assert "Example" in grouped_guide["start_at_choices"]["1"]
    guide_data = get(w / "guides/field.json")
    assert guide_data["dialogue"] == "requests-v2"
    groups = guide_data["units"]
    assert [s["title"] for s in groups] == ["In the field", "At home"]
    assert "### Example" in groups[0]["body"]
    assert "\n".join(g["body"] for g in groups) == board
    # Two sequential explanations of one task, then a question about the
    # earlier part. This should not send the reader back to the whole task.
    path = w / "lessons/field.json"
    grouped = {
        "guide_sha256": guide_data["guide_sha256"],
        "summary": "合并两个样地的计数。",
        "teaching_language": "zh",
        "lectures": [
            {
                "unit": 1,
                "request": "怎么记录样地里的植株？",
                "text": "每个样地的植株只数一次。",
                "items": ["setup"],
            },
            {
                "unit": 1,
                "start_at": "Example",
                "request": "接着算总数。",
                "text": "两个样地分别有两株和四株，合计六株。",
                "items": ["case"],
            },
            {
                "unit": 2,
                "request": "继续讲下一节。",
                "text": "程序把这两个数相加。",
                "items": ["case"],
            },
        ],
        "closing": {"request": "请概括计数方法。", "text": "先排除重复计数，再求和。"},
    }
    put(path, grouped)
    qp = w / "questions/field.json"
    boundary = {
        "unit": 1,
        "basis": "只数一次",
        "ask": "横跨两个样地的植株怎么算？",
        "answer": "按根部所在的样地计数。",
        "value": "两个样地有公共边界，容易重复计数。",
    }
    put(
        qp,
        {"lecture_sha256": run("listen", w, "field")["lecture_sha256"], "questions": [boundary]},
    )
    run("check", w, "field")
    ordered = [
        ("explain", ZH[0], grouped["lectures"][0]["text"]),
        ("explain", ZH[1], grouped["lectures"][1]["text"]),
        ("followup", boundary["ask"], boundary["answer"]),
        ("explain", ZH[1], grouped["lectures"][2]["text"]),
        ("summary", ZH[2], grouped["closing"]["text"]),
    ]
    with ZipFile(w / "checks/field/lesson.ridoc") as arc:
        pkg = json.loads(arc.read("package.json"))
        lid = pkg["lesson_order"][0]
        ns = assert_history(arc, pkg["lessons"][lid], ordered)
        content = json.loads(arc.read("documents/" + ns[1]["after_document_ref"] + ".json"))[
            "content_json"
        ]["content"]
        spans = [
            [v["path"][0] for v in n["decision_metadata"]["board_reply_location"]["targets"]]
            for n in ns[2:-1]
        ]
        assert spans[0] == spans[2]
        assert spans[0] + spans[1] + spans[3] == list(range(len(content)))
        assert content[spans[1][0]]["content"][0]["text"] == "Example"
    preview = (w / "checks/field/preview.html").read_text()
    assert_preview(preview, ordered)
    assert re.findall(r'<button class="locate" data-to="([^"]+)"', preview) == [
        "-1",
        "3",
        "-1",
        "4",
    ]
    qp.unlink()
    grouped["lectures"][1]["start_at"] = "Unknown heading"
    put(path, grouped)
    run("check", w, "field", code=2)
    aux.unlink()
    a = run("guide", w, "field")
    guide = get(w / "guides/field.json")["units"]
    assert [s["title"] for s in guide] == ["Method", "Example", "Method"]
    assert guide[0]["path"] == ["Counting observations", "In the field", "Method"]
    assert "mark the start" in guide[0]["body"] and "Count individuals once" in guide[0]["body"]
    assert "At home" in guide[2]["body"]
    path = w / "lessons/field.json"
    lectures = [
        {"unit": 1, "text": "Start at the same marker on each visit.", "items": ["setup"]},
        {
            "unit": 1,
            "text": "Record each site separately to avoid counting a plant twice.",
            "items": ["case"],
        },
        {"unit": 2, "text": "Two observations plus four give six observations.", "items": ["case"]},
        {
            "unit": 3,
            "text": "The script adds the two site counts and prints six.",
            "items": ["case"],
        },
    ]
    requests = [
        "Start with the field method.",
        "Keep going with the individual sites.",
        EN[1],
        EN[1],
    ]
    for lead, prompt in zip(lectures, requests, strict=True):
        lead["request"] = prompt
    d = {
        "guide_sha256": a["guide_sha256"],
        "summary": "Compare two sites.",
        "lectures": lectures,
        "closing": {
            "request": "Summarize the method.",
            "text": "Check each site before combining its count.",
        },
        "teaching_language": "en",
    }
    for bad in (
        lectures[2:],
        lectures[:-1],
        lectures[::-1],
        [{**lectures[0], "request": ""}, *lectures[1:]],
        [lectures[0], {**lectures[1], "request": " "}, *lectures[2:]],
        [{**lectures[0], "request": lectures[0]["text"]}, *lectures[1:]],
        [{**lectures[0], "request": "<b>Start here.</b>"}, *lectures[1:]],
        [{**lectures[0], "request": "Start with [[visual:plant]]."}, *lectures[1:]],
        [{**lectures[0], "request": "01.1 · Method"}, *lectures[1:]],
        [{**lectures[0], "request": "Method"}, *lectures[1:]],
        [{k: v for k, v in lectures[0].items() if k != "request"}, *lectures[1:]],
        [{**lectures[0], "ask": "Teach me."}, *lectures[1:]],
    ):
        put(path, {**d, "lectures": bad})
        run("listen", w, "field", code=2)
    for closing in (
        {"text": "Missing the request."},
        {**d["closing"], "request": " "},
        {**d["closing"], "request": "Summarize [[visual:plant]]."},
    ):
        put(path, {**d, "closing": closing})
        run("listen", w, "field", code=2)
    put(path, d)
    result = run("listen", w, "field")
    assert result["lectures"] == 4 and result["sections"] == 3
    assert run("status", w)["structure_ready"] == ["field", "short"]
    qp = w / "questions/field.json"
    q = {
        "unit": 1,
        "ask": "What if a plant touches the boundary?",
        "answer": "Include only plants rooted inside. Mark the boundary before counting.",
        "basis": "counting a plant twice",
        "value": "A shared boundary could bias counts.",
    }
    q2 = {
        "unit": 1,
        "ask": "Can a plant on the line count twice?",
        "answer": "Assign it to the site on the left once and use the same convention throughout.",
        "basis": "rooted inside",
        "value": "A root may fall exactly on the line.",
    }
    for row in [
        {**q, "unit": 2},
        {**q, "value": ""},
        {**q, "answer": lectures[0]["text"]},
        {**q, "basis": "unrelated"},
        {**q, "ask": "Continue."},
        {**q, "ask": "继续讲下一节。"},
        *[{**q, "ask": prompt} for prompt in (*ZH, *EN, *FR)],
    ]:
        put(qp, {"lecture_sha256": result["lecture_sha256"], "questions": [row]})
        assert "field" in run("status", w)["remaining"], row
    extra = {"lecture_sha256": result["lecture_sha256"], "questions": [q, q2]}
    put(qp, extra)
    put(path, {**d, "closing": {**d["closing"], "text": "Count the sites independently."}})
    assert "field" in run("status", w)["remaining"]
    put(path, d)
    run("check", w)
    assert get(path) == d and get(w / "lessons/short.json") == short
    expected = {
        "field": [
            ("explain", EN[0], lectures[0]["text"]),
            ("explain", EN[1], lectures[1]["text"]),
            ("followup", q["ask"], q["answer"]),
            ("followup", q2["ask"], q2["answer"]),
            ("explain", EN[1], lectures[2]["text"]),
            ("explain", EN[1], lectures[3]["text"]),
            ("summary", EN[2], d["closing"]["text"]),
        ],
        "short": [
            ("explain", FR[0], short["lectures"][0]["text"]),
            ("explain", FR[1], short["lectures"][1]["text"]),
            ("summary", FR[2], short["closing"]["text"]),
        ],
    }
    html = (w / "checks/field/preview.html").read_text()
    assert_preview(html, expected["field"])
    assert_preview((w / "checks/short/preview.html").read_text(), expected["short"])
    assert html.count('<button class="locate"') == 6
    transcript = html.split("<aside>", 1)[1].split("</aside>", 1)[0]
    assert "<details" not in transcript and 'role="heading"' not in transcript
    for lid in ("short", "field"):
        folder, checklist = request(w, lid)
        report = submit_inventory(w, lid, folder, checklist)
        put(
            folder / "missing.json",
            {**report, "checks": {**report["checks"], "knowledge_structure": ""}},
        )
        run("record", w, lid, folder / "missing.json", code=2)
        for check in ("board_readability", "dialogue_flow", "transfer_application"):
            assert report["checks"][check]
            put(folder / "missing.json", {**report, "checks": {**report["checks"], check: ""}})
            run("record", w, lid, folder / "missing.json", code=2)
        if lid == "field":
            put(folder / "missing.json", {**report, "question_value": {}})
            run("record", w, lid, folder / "missing.json", code=2)
        if "locator_notes" in report:
            put(folder / "missing-locator.json", report)
            run("record", w, lid, folder / "missing-locator.json", code=2)
            for n in report["locator_notes"]:
                report["locator_notes"][n]="Checked both utterances against their shared range."
        put(folder / "complete.json", report)
        assert run("record", w, lid, folder / "complete.json")["status"] == "pass"
    report = get(w / "reviews/field/history.json")[-1]["report"]
    assert report["checks"]["knowledge_structure"]
    assert len(report["question_value"]) == 2
    assert "question_value" not in get(w / "reviews/short/history.json")[-1]["report"]
    out = root / "final"
    run("build", w, out)
    info = get(out / "课程目录.json")
    assert (out / "学习路线.html").is_file()
    for f in out.rglob("*"):
        if f.suffix == ".ridoc":
            with ZipFile(f) as z:
                assert all(b"PRIVATE_" not in z.read(name) for name in z.namelist())
        elif f.is_file():
            assert b"PRIVATE_" not in f.read_bytes()
    assert [x["id"] for x in info["lessons"]] == ["field", "short"]
    for row in info["lessons"]:
        assert row["dialogue"] == "requests-v2"
        assert row["followups"] == (2 if row["id"] == "field" else 0)
        assert_preview((out / row["preview"]).read_text(), expected[row["id"]])
        with ZipFile(out / row["file"]) as arc:
            pkg = json.loads(arc.read("package.json"))
            assert_history(arc, pkg["lessons"][pkg["lesson_order"][0]], expected[row["id"]])
    with ZipFile(out / info["packages"][0]["file"]) as arc:
        pkg = json.loads(arc.read("package.json"))
        for key, lid in zip(("field", "short"), pkg["lesson_order"], strict=True):
            nodes = assert_history(arc, pkg["lessons"][lid], expected[key])
            if key == "short":
                continue
            msgs = [x["decision_metadata"] for x in nodes[2:]]
            assert [m["covered_section_ids"] for m in msgs] == [
                ["1"],
                ["1"],
                ["1"],
                ["1"],
                ["2"],
                ["3"],
                [],
            ]
            assert q["value"] not in json.dumps(nodes)
            doc = json.loads(arc.read("documents/" + nodes[1]["after_document_ref"] + ".json"))
            content = doc["content_json"]["content"]
            assert [v["attrs"]["level"] for v in content if v["type"] == "heading"] == [
                1,
                2,
                3,
                3,
                2,
                3,
            ]
            assert {"table", "blockMath", "codeBlock"} <= {t["type"] for t in content}
            spans = [
                [t["path"][0] for t in x["board_reply_location"]["targets"]] for x in msgs[:-1]
            ]
            assert spans[:4] == [spans[0]] * 4
            assert spans[0] + spans[4] + spans[5] == list(range(len(content)))
    put(w / "boards/field.md", board + "\n\nA new paragraph.")
    assert "field" in run("status", w)["remaining"]
    run("guide", w, "field")
    assert "field" in run("status", w)["remaining"]
    run("build", w, root / "stale", code=2)
    print(
        "Verified board hierarchy, code, formulas, anchors, optional questions, multilingual "
        "requests-v2 dialogue and requests-v1 replay in RIDOC and previews."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as t:
        exercise(Path(t))
