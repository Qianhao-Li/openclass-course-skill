"""End-to-end checks with synthetic raw materials, isolated from the author's own projects."""

import json
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/course.py"
if not CLI.is_file():
    CLI = ROOT / "plugins/openclass/skills/openclass-course/scripts/course.py"


def run(*args, code=0):
    r = subprocess.run(
        [sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True, timeout=180
    )
    assert r.returncode == code, (args, r.stdout, r.stderr)
    return json.loads(r.stdout) if r.stdout else None


def put(p, data):
    p.write_text(
        json.dumps(data, ensure_ascii=False) if not isinstance(data, str) else data, encoding="utf-8"
    )


def get(p):
    return json.loads(p.read_text())


def arrange(w, code=0, **new):
    put(w / "intent.json", {"purpose":"personal","brief": "Teach the specified units.", "source_display": {"mode": "none"}, **new})
    return run("arrange", w, code=code)


def draft(w):
    for l in get(w / "plan.json")["lessons"]:
        t = get(w / f"tasks/{l['id']}.json")
        put(
            w / f"lessons/{t['id']}.json",
            dict(
                id=t["id"],
                task_sha256=t["task_sha256"],
                summary="Read the selected example.",
                sections=[
                    dict(
                        title=t["title"],
                        items=t["items"],
                        body="Read the example in this section.",
                        lecture=dict(text="Read the selected values.", items=t["items"]),
                    )
                ],
                closing={"text": "Compare the examples."},
            ),
        )


def test_intent(tmp):
    a, b, practice, answers = [tmp / n for n in ["a.md", "b.md", "p.md", "answers.md"]]
    put(
        a,
        "# Algebra\n## Linear\n### Slope\nUse two points.\n#### Example 1\nKeep it here.\n### Origin\nAt zero.\n",
    )
    put(b, "# Other approach\n## Slope\nUse a graph.\n")
    put(practice, "# Practice\n## Origin\nQuestion B\n## Slope\nQuestion A")
    put(answers, "# Answers\n## Slope\nTwo\n## Origin\nZero")
    w = tmp / "solo"
    run("discover", w, "--purpose", "personal", a, "--brief", "All sections")
    assert arrange(w)["lessons"] == 2
    rows = get(w / "plan.json")["lessons"]
    assert [r["units"] for r in rows] == [["s1.3"], ["s1.4"]]
    assert "L 3–6" in rows[0]["sources"][0]["loc"]
    w = tmp / "multi"
    run("discover", w, "--purpose", "personal", a, b, "--brief", "Make courses.")
    assert run("arrange", w, code=3)["status"] == "ask_user"
    assert not (w / "plan.json").exists() and not (w / "tasks").exists()
    assert arrange(w, mode="separate")["packages"] == {"s1": 2, "s2": 1}
    draft(w)
    out = tmp / "independent"
    from review_fixture import accept_test_data
    accept_test_data(w)
    assert run("build", w, out)["packages"] == 2
    assert not (out / "课程包.ridoc").exists()
    for n, count in (("s1", 2), ("s2", 1)):
        assert len(run("inspect", out / f"分包/{n}/课程包.ridoc")["lessons"]) == count
    assert arrange(w, 3, questions=["Separate or combined?"])["status"] == "ask_user"
    run("build", w, tmp / "blocked", code=2)
    assert not (tmp / "blocked").exists()
    assert arrange(w, 3, mode="integrate")["status"] == "design_course"
    sequence = [
        {"title": "Rate of change", "units": ["s1.3", "s2.2"]},
        {"title": "Intercept", "units": ["s1.4"]},
    ]
    arrange(w, 2, mode="integrate", lessons=sequence[:1])
    arrange(w, 2, mode="integrate", lessons=sequence + sequence)
    assert arrange(w, mode="integrate", lessons=sequence)["lessons"] == 2
    assert len(get(w / "plan.json")["lessons"][0]["sources"]) == 2
    assert len(run("status", w)["remaining"]) == 2
    draft(w)
    from review_fixture import accept_test_data
    accept_test_data(w)
    assert run("build", w, tmp / "combined")["packages"] == 1
    assert (
        arrange(
            w, mode="goal", scope=["s1.3", "s2.2"], scope_reason="Only slope", lessons=sequence[:1]
        )["lessons"]
        == 1
    )
    assert (
        arrange(w, mode="primary", roles={"s2": "supplement"}, links={"s1.3": ["s2.2"]})["lessons"] == 2
    )
    assert len(get(w / "plan.json")["lessons"][0]["sources"]) == 2
    put(w / "intent.json", {"brief": "Change allocation"})
    run("plan", w, code=2)
    w = tmp / "pair"
    run("discover", w, "--purpose", "personal", a, practice, answers, "--brief", "Lecture then practice")
    roles = {"s2": "practice", "s3": "answer"}
    assert arrange(w, 3, roles=roles)["status"] == "review_sources"
    assert arrange(w, roles=roles, links={"s2.3": ["s3.2"], "s2.2": ["s3.3"]})["lessons"] == 4
    order = get(w / "plan.json")["lessons"]
    assert [l["units"][0] for l in order] == ["s1.3", "s2.3", "s1.4", "s2.2"]
    assert [r["id"] for r in order[1]["sources"]] == ["s2", "s3"]
    assert all("s3" not in k for x in order for k in x["units"])
    print(
        "Verified scope, separate packages, integration, paired order, primary, ambiguity and stale intent."
    )


def test_unstructured(tmp):
    source = tmp / "notes.txt"
    put(source, "Start from a table. Then recover a rate.")
    w = tmp / "u"
    run("discover", w, "--purpose", "personal", source, "--brief", "No advance catalog")
    assert arrange(w, 3)["status"] == "review_sources"
    parts = [
        {"title": "Table", "loc": "line 1, first sentence"},
        {"title": "Rate", "loc": "line 1, second sentence"},
    ]
    assert arrange(w, units={"s1": parts})["lessons"] == 2
    put(source, "Changed")
    run("status", w, code=2)
    repo = tmp / "project"
    repo.mkdir()
    put(repo / "README.md", "# Contents\n[Begin](10.md)\n[Then](2.ipynb)")
    put(repo / "10.md", "# Basis\n## Axis\nTime.\n## Rate\nSlope.")
    put(repo / ".env", "SAMPLE")
    (repo / "unrelated.md").symlink_to(source)
    put(
        repo / "2.ipynb",
        {
            "cells": [
                {"cell_type": "markdown", "source": ["# Graph"]},
                {"cell_type": "code", "source": ["raise Exception()"]},
            ]
        },
    )
    put(repo / "main.py", "raise Exception()")
    w = tmp / "g"
    run("discover", w, "--purpose", "personal", repo, "--brief", "Read the lessons")
    inv = get(w / "sources.json")["files"]["s1"]
    assert ".env" not in inv["members"] and "unrelated.md" not in inv["members"]
    assert arrange(w, 3)["status"] == "review_sources"
    assert arrange(w, reviewed=["s1"])["lessons"] == 3
    rows = get(w / "plan.json")["lessons"]
    assert [r["title"].split(" ", 1)[1].split(" #")[0] for r in rows] == ["Axis", "Rate", "Graph"]
    assert "cells 1–2" in rows[-1]["sources"][0]["loc"]
    arrange(w, 2, units={"s1": [{"title": "X", "file": ".env", "loc": "line 1"}]})
    assert (
        arrange(w, units={"s1": [{"title": "Entry", "file": "main.py", "loc": "line 1"}]})["lessons"]
        == 1
    )
    put(repo / "main.py", "Changed")
    run("status", w, code=2)
    print(
        "Verified unstructured text, repository order, Notebook cells, no code execution, pinned inputs."
    )


def test_ebooks(tmp):
    epub = tmp / "book.epub"
    with zipfile.ZipFile(epub, "w") as z:
        z.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>',
        )
        z.writestr(
            "OEBPS/content.opf",
            '<package><manifest><item id="nav" properties="nav" href="nav.xhtml"/></manifest></package>',
        )
        z.writestr(
            "OEBPS/nav.xhtml",
            '<html xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol><li><span>Unit</span><ol><li><a href="ch.xhtml#a">Part A</a></li><li><a href="ch.xhtml#b">Part B</a></li></ol></li></ol></nav></body></html>',
        )
        z.writestr(
            "OEBPS/ch.xhtml", '<html><body><h2 id="a">Part A</h2><h2 id="b">Part B</h2></body></html>'
        )
    w = tmp / "epub"
    run("discover", w, "--purpose", "personal", epub, "--brief", "Whole book")
    assert arrange(w)["lessons"] == 2
    assert get(w / "plan.json")["lessons"][1]["sources"][0]["loc"] == "OEBPS/ch.xhtml#b"
    py = Path(run("doctor")["openclass"]) / ".venv/bin/python"
    subprocess.run(
        [
            str(py),
            "-c",
            """from reportlab.pdfgen.canvas import Canvas
from docx import Document
import sys
from pathlib import Path
p=Path(sys.argv[1])
d=Document()
d.add_heading("Chapter",1)
d.add_heading("One",2)
d.add_paragraph("First")
d.add_heading("Two",2)
d.save(p/'book.docx')
for name in ('outline','plain','image'):
 c=Canvas(str(p/(name+'.pdf')))
 for i,title in enumerate(['Chapter 1 Foundations','1.1 Tabulation','1.2 Comparison']):
  if name=='outline':
   c.bookmarkPage(str(i))
   c.addOutlineEntry(title,str(i),level=0 if not i else 1)
  if name!='image':c.drawString(22,620,title)
  c.showPage()
 c.save()""",
            str(tmp),
        ],
        check=True,
    )
    for name in ["book.docx", "plain.pdf", "outline.pdf", "image.pdf"]:
        w = tmp / (name + "-batch")
        report = run("discover", w, "--purpose", "personal", tmp / name, "--brief", "Whole book")
        if name == "image.pdf":
            assert arrange(w, 3)["status"] == "review_sources"
            continue
        assert report["sources"]["s1"]["leaves"] == 2
        assert arrange(w, reviewed=["s1"])["lessons"] == 2
        if name.endswith("pdf"):
            assert get(w / "plan.json")["lessons"][0]["sources"][0]["pages"] == [2, 3]
    print(
        "Verified EPUB navigation, Word headings, PDF bookmarks, heading fallback and image-only review."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        root = Path(directory)
        test_intent(root)
        test_unstructured(root)
        test_ebooks(root)
