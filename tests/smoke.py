"""Build a synthetic course using only public dependencies, then inspect its actual script."""

import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
CLI = BASE / "scripts/course.py"


def run(*args, ok=True):
    completed = subprocess.run(
        [sys.executable, str(CLI), *map(str, args)], text=True, capture_output=True, timeout=180
    )
    if ok and completed.returncode:
        raise RuntimeError(completed.stderr)
    if not ok:
        assert completed.returncode, completed.stdout
    return completed.stdout


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def test_public_runtime(tmp):
    env = json.loads(run("doctor"))
    pdf = tmp / "note.pdf"
    subprocess.run(
        [
            str(Path(env["openclass"]) / ".venv/bin/python"),
            "-c",
            """import sys
from reportlab.pdfgen.canvas import Canvas
page=Canvas(sys.argv[1])
page.bookmarkPage('intro')
page.addOutlineEntry('Intro','intro')
page.drawString(32,710,'Input x is doubled. Compare inputs 1 and 3.')
page.save()""",
            str(pdf),
        ],
        check=True,
    )
    source = tmp / "practice.md"
    source.write_text("Double 4. Explain the rule.")
    w = tmp / "batch"
    assert json.loads(run("intake", w, "--purpose", "personal", pdf, source))["s1"]["bookmarks"] == 1
    run("pages", w, "s1", 1)
    assert "doubled" in (w / "pages/s1/1.txt").read_text()
    assert (w / "pages/s1/1.png").is_file()
    run("pages", w, "s1", 2, ok=False)
    plan = {
        "title": "Doubling",
        "source_display": {"mode": "none"},
        "brief": "Teach and practise the same operation.",
        "lessons": [
            {
                "id": "concept",
                "title": "Double an input",
                "sources": [{"id": "s1", "pages": [1]}],
                "items": ["rule"],
            },
            {
                "id": "practice",
                "title": "Try it",
                "sources": [{"id": "s2", "loc": "First paragraph"}],
                "items": ["example"],
            },
        ],
    }
    write(w / "plan.json", plan)
    run("plan", w)
    for row in plan["lessons"]:
        key = row["id"]
        task = json.loads((w / "tasks" / (key + ".json")).read_text())
        concept = key == "concept"
        draft = {
            "id": key,
            "task_sha256": task["task_sha256"],
            "summary": row["title"],
            "sections": [
                {
                    "title": "Add two equal amounts",
                    "items": row["items"],
                    "body": "Use $y=2x$. Move the slider from 1 to 3.\n\n[[visual:twice]]"
                    if concept
                    else "Find $4+4=8$.",
                    "lecture": {
                        "text": "The input is added to itself. Two copies of four give eight.",
                        "items": row["items"],
                    },
                    "followups": [
                        {
                            "basis": "added to itself",
                            "ask": "What happens to zero?",
                            "answer": "Two zeroes still sum to zero.",
                        },
                    ],
                }
            ],
            "teaching_language": "en",
            "closing": {"text": "Multiply the input by two."},
        }
        if concept:
            draft["visuals"] = {
                "twice": {
                    "title": "Double",
                    "description": "Two copies of x",
                    "purpose": "Read twice the input.",
                    "engine": "parameter",
                    "payload": {
                        "input": {"label": "Input", "min": 0, "max": 4, "initial": 1, "step": 1},
                        "outputs": [{"label": "Double", "expression": "2*x", "digits": 0}],
                    },
                }
            }
        path = w / "lessons" / (key + ".json")
        write(path, draft)
        if concept:
            run("build", w, tmp / "incomplete", ok=False)
            assert not (tmp / "incomplete").exists()
    run("check", w)
    proof = json.loads((w / "checks/concept/check.json").read_text())
    assert next(iter(proof["visuals"].values()))["interactions"]
    out = tmp / "course"
    from review_fixture import accept_test_data
    accept_test_data(w)
    run("build", w, out)
    assert (out / "课程说明.txt").exists()
    archive = out / "课程包.ridoc"
    info = json.loads(run("inspect", archive))
    assert [x["title"] for x in info["lessons"]] == [x["title"] for x in plan["lessons"]]
    selected = info["lessons"][0]["id"]
    detail = json.loads(run("inspect", archive, "--lesson", selected, "--include-text"))
    steps = detail["lessons"][0]["steps"]
    assert [s["kind"] for s in steps] == list("CCMMM")
    assert [s["dialogue_kind"] for s in steps[2:]] == ["explain", "followup", "summary"]
    assert steps[2]["user_message_origin"] == "authored_learning_prompt"
    assert steps[2]["question"] == "01 · Add two equal amounts"
    assert steps[3]["question"] == "What happens to zero?"
    assert steps[4]["question"] == "Lesson recap"
    converted = tmp / "converted.agentpkg"
    run("convert", archive, converted)
    with zipfile.ZipFile(converted) as z:
        index = json.loads(z.read("profiles/openclass.lesson/profile.json"))["learning_scripts"]
    assert [len(s["event_ids"]) for s in index] == [5, 5]
    assert len(list((out / "逐课").glob("*.ridoc"))) == 2
    run("build", w, out, ok=False)
    source.write_text("Changed source.")
    run("build", w, tmp / "stale", ok=False)
    print("Verified material selection, PDF pages, coverage, slider, replay, scripts and conversion.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        test_public_runtime(Path(folder))
