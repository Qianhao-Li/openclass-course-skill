"""Round-trip an invented problem and its answer key, including the selected attribution policy."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from planning import arrange, get, put, run


def test_author_choice(tmp):
    main, support = tmp / "source-a.md", tmp / "key-b.md"
    put(main, "# Rates\n## Percent\nSolve the example.")
    put(support, "# Answers\n## Percent\n75 percent.")
    solo = tmp / "single"
    run("discover", solo, "--purpose", "personal", main, "--brief", "一节一课")
    assert run("arrange", solo, code=3)["status"] == "ask_user"
    assert run("status", solo, code=3)["status"] == "ask_user"
    assert not (solo / "plan.json").exists() and not (solo / "tasks").exists()
    # Even older manual plans cannot silently publish their raw source metadata.
    manual = tmp / "manual"
    run("intake", manual, "--purpose", "personal", main)
    put(
        manual / "plan.json",
        dict(
            title="Practice",
            brief="Teach",
            lessons=[
                dict(id="q1", title="Rates", sources=[dict(id="s1", loc="L1")], items=["rates"])
            ],
        ),
    )
    assert run("plan", manual, code=3)["status"] == "ask_user"
    assert not (manual / "tasks").exists()
    w = tmp / "batch"
    run("discover", w, "--purpose", "personal", main, support, "--brief", "为初中生制作一套课")
    assert len(run("arrange", w, code=3)["questions"]) == 2
    assert arrange(w, 3, source_display={"mode": "none"})["status"] == "ask_user"
    unknown = arrange(w, 3, mode="separate", source_display={"mode": "partial"})
    assert unknown["status"] == "ask_user" and len(unknown["questions"]) == 1
    assert not (w / "plan.json").exists()
    assert arrange(w, 3, source_display={"mode": "partial", "rules": [{}]})["status"] == "ask_user"
    arrange(
        w,
        2,
        mode="separate",
        source_display={"mode": "partial", "rules": [{"kinds": ["misspelling"]}]},
    )
    assert arrange(w, mode="separate", source_display={"mode": "none"})["packages"] == {
        "s1": 1,
        "s2": 1,
    }
    assert "source-a" not in (w / "plan.json").read_text()
    print(
        "Confirmed required choice, multi-source ambiguity, partial follow-up and explicit opt-out."
    )


def materials(root):
    py = Path(run("doctor")["openclass"]) / ".venv/bin/python"
    subprocess.run(
        [
            str(py),
            "-c",
            """from reportlab.pdfgen.canvas import Canvas
from pathlib import Path
from PIL import Image
import sys
p=Path(sys.argv[1])
for name,title,lines in [
 ("PRIVATE-QUESTION","Practice",["Exercise 3. Of 20 books, 15 have been borrowed. Find the percentage.  p.48"]),
 ("PRIVATE-KEY","Answers",["Answer to Exercise 3. 75%  p.12","Solution. Divide 15 by 20.  p.13"])]:
 c=Canvas(str(p/(name+".pdf")))
 c.drawString(80,650,title)
 c.showPage()
 for line in lines:
  c.drawString(80,630,line)
  c.showPage()
 c.save()
Image.new("RGB",(30,30),"blue").save(p/"square.png")""",
            str(root),
        ],
        check=True,
    )


def draft(t):
    return dict(
        id=t["id"],
        task_sha256=t["task_sha256"],
        summary="判断部分占整体的比例。",
        sections=[
            dict(
                title="借出了多少本书",
                items=t["items"],
                body="书架共有 20 本书，借出了 15 本。借出比例是多少？",
                citations=[
                    dict(
                        ref=1,
                        kind="question",
                        title="比例练习册",
                        page=48,
                        pdf_pages=[2],
                        location="练习 3",
                        part="q3",
                    )
                ],
                lecture=dict(
                    text="借出比例是 75%。用借出的 15 本除以总数 20 本，表示借出的书在全部图书中占的份额。",
                    items=t["items"],
                    citations=[
                        dict(
                            ref=2,
                            kind="answer",
                            title="配套答案册",
                            page=12,
                            pdf_pages=[2],
                            location="答案 3",
                            part="q3",
                        )
                    ],
                ),
                followups=[
                    dict(
                        basis="除以总数",
                        ask="怎么判断用哪个数作分母？",
                        answer="20 本是全部图书。用 15 除以 20 得到 0.75，换算成百分数就是 75%。",
                        citations=[
                            dict(
                                ref=2,
                                kind="solution",
                                title="配套答案册",
                                page=13,
                                pdf_pages=[3],
                                location="解法 3",
                                part="q3",
                            )
                        ],
                    ),
                ],
            )
        ],
        closing=dict(text="先找整体，再用部分除以整体。"),
    )


def read_course(path):
    with ZipFile(path) as archive:
        values = [
            (f, json.loads(archive.read(f))) for f in archive.namelist() if f.endswith(".json")
        ]
    nodes = [v for f, v in values if f.startswith("nodes/")]
    return json.dumps(values, ensure_ascii=False), nodes


def test_visibility(tmp):
    materials(tmp)
    w = tmp / "work"
    run(
        "discover",
        w,
        "--purpose", "personal",
        tmp / "PRIVATE-QUESTION.pdf",
        tmp / "PRIVATE-KEY.pdf",
        "--brief",
        "用题册和答案册讲占比",
    )
    request = dict(
        title="借书比例",
        roles={"s2": "answer"},
        units={
            "s1": [dict(title="读懂借书比例", pages=[2], loc="INTERNAL-A")],
            "s2": [dict(title="说明", pages=[2, 3], loc="INTERNAL-B")],
        },
        links={"s1.u1": ["s2.u1"]},
    )
    policies = {
        "all": {"mode": "all"},
        "partial": {
            "mode": "partial",
            "rules": [
                {"kinds": ["question"], "fields": ["title", "page"]},
                {"kinds": ["answer"], "fields": ["page"]},
            ],
        },
        "none": {"mode": "none"},
    }
    hashes = set()
    for label, policy in policies.items():
        assert arrange(w, **request, source_display=policy)["lessons"] == 1
        planned = get(w / "plan.json")
        lesson = planned["lessons"][0]["id"]
        t = get(w / "tasks" / (lesson + ".json"))
        assert t["source_display"] == policy
        assert t["task_sha256"] not in hashes
        hashes.add(t["task_sha256"])
        assert len(get(w / "course-map.json")["lessons"][0]["sources"]) == 2
        if label != "all":
            assert lesson in run("status", w)["remaining"]
            run("build", w, tmp / "stale", code=2)
        d = draft(t)
        path = w / "lessons" / (lesson + ".json")
        if label == "all":
            bad = draft(t)
            bad["sections"][0]["citations"][0]["pdf_pages"] = [1]
            put(path, bad)
            assert lesson in run("status", w)["remaining"]
            bad = draft(t)
            bad["sections"][0]["lecture"].pop("citations")
            bad["sections"][0]["followups"][0].pop("citations")
            put(path, bad)
            assert lesson in run("status", w)["remaining"]
        if label == "none":
            (w / "square.png").write_bytes((tmp / "square.png").read_bytes())
            d["sections"][0]["body"] += "\n\n[[visual:square]]"
            d["visuals"] = {
                "square": {"image": "square.png", "caption": "色块", "credit": "PRIVATE-CREDIT"}
            }
        if label == "none":
            pasted = draft(t)
            pasted["sections"][0]["lecture"]["text"] += "\n\n答案出处 · 《配套答案册》第 12 页"
            put(path, pasted)
            assert lesson in run("status", w)["remaining"]
        put(path, d)
        run("check", w)
        out = tmp / label
        from review_fixture import accept_test_data
        accept_test_data(w)
        run("build", w, out)
        preview = (w / "checks" / lesson / "preview.html").read_text()
        files = [out / "课程包.ridoc", *list((out / "逐课").glob("*.ridoc"))]
        assert len(files) == 2
        for package in files:
            raw, nodes = read_course(package)
            assert len(nodes) == 5
            all_meta = [n["decision_metadata"].get("source_references", []) for n in nodes]
            assert sum(len(x) for x in all_meta) == {"all": 3, "partial": 2, "none": 0}[label]
            for n in nodes:
                if n.get("assistant_message", "").startswith("借出比例"):
                    refs = n["decision_metadata"].get("source_references", [])
                    assert ("第 12 页" in str(refs)) == (label != "none")
                    assert "第 48 页" not in str(refs)
            assert "75%" in raw and "0.75" in raw
            for text in (preview, raw):
                for token in ["比例练习册", "第 48 页", "第 12 页"]:
                    assert (token in text) == (label != "none"), (label, token)
                for token in ["配套答案册", "练习 3", "答案 3", "第 13 页", "解法 3"]:
                    assert (token in text) == (label == "all"), (label, token)
                assert not any(token in text for token in ["PRIVATE-", "INTERNAL-", "PDF 第 2 页"])
            assert all(v["sha256"] not in raw for v in t["sources"])
        guide = "".join(f.read_text() for f in out.iterdir() if f.suffix in {".json", ".txt"})
        assert not any(
            token in guide for token in ["INTERNAL-", "PRIVATE-", "配套答案册", "source_units"]
        )
        assert get(path) == d
    assert arrange(w, 3, **request, source_display={"mode": "partial"})["status"] == "ask_user"
    run("build", w, tmp / "blocked", code=2)
    assert not (tmp / "blocked").exists()
    # One physical volume, multiple independently selectable parts and fields.
    policy = dict(
        mode="partial",
        rules=[
            dict(targets=["board"], kinds=["question"], parts=["q3"], fields=["title"]),
            dict(targets=["chat"], kinds=["answer"], sources=["s2"], fields=["page"]),
        ],
    )
    arrange(w, **request, source_display=policy)
    task = get(w / "tasks" / (lesson + ".json"))
    d = draft(task)
    del d["sections"][0]["lecture"]["citations"][0]["page"]
    put(path, d)
    run("check", w)
    text = (w / "checks" / lesson / "preview.html").read_text()
    assert "比例练习册" in text and "第 48 页" not in text
    assert "PDF 第 2 页" in text and "配套答案册" not in text and "第 13 页" not in text
    assert "75%" in text

    print(
        "Verified all, selective and hidden citations on the board, replies, preview, item metadata and both RIDOC outputs."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        test_author_choice(root)
        test_visibility(root)
