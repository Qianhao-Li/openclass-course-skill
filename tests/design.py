"""Only synthetic inputs. Check ordering, exact title tags and provenance through delivery."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote
import re

from planning import arrange, draft, get, put, run
from review_fixture import accept_test_data


def blueprint():
    return dict(
        learner="Can count",
        target="Compare totals under two price plans",
        modules=[
            dict(
                id="diff",
                title="Compare #Cost ＃ＣＯＳＴ",
                requires=["sum"],
                tags=["Cost"],
                goal="Compare totals",
                check="Confirm ties",
                items=["difference"],
                exercise="Compare 3+2 and 2+3.",
            ),
            dict(
                id="sum",
                title="Add fees",
                tags=["Fixed fees", "Cost"],
                goal="Find the sum",
                check="Substitute zero",
                items=["total"],
                exercise="Find 3+2.",
            ),
        ],
        final=dict(
            title="Choose a plan",
            requires=["diff"],
            tags=["Cost", "Comparison"],
            goal="Make a choice",
            check="Explain all cases",
            items=["reason"],
            exercise="Compare 3+n and 2n for nonnegative integers.",
        ),
    )


def goal(tmp):
    w = tmp / "intent"
    run("discover", w, "--purpose", "personal", "--mode", "goal", "--brief", "I want to compare two prices.")
    spec = blueprint()

    def plan(code=0, **kwargs):
        return arrange(w, code, title="Prices", mode="goal", design=spec, **kwargs)

    spec["modules"][1]["requires"] = ["diff"]
    plan(2)
    spec = blueprint()
    spec["final"]["requires"] = ["sum"]
    plan(2)
    spec = blueprint()
    assert plan(3, max_lessons=2)["proposed"] == 3
    assert plan()["lessons"] == 3
    order = get(w / "plan.json")["lessons"]
    assert order[0]["title"] == "01.01 Add fees #[Fixed fees] #Cost"
    assert order[1]["title"] == "02.01 Compare #Cost"
    assert all(not r["sources"] and r["tags"] for r in order)
    draft(w)
    accept_test_data(w)
    out = tmp / "ready"
    run("build", w, out)
    assert len(list((out / "逐课").glob("*/*.ridoc"))) == 3
    assert len(run("inspect", out / "课程包.ridoc")["lessons"]) == 3
    page = (out / "学习路线.html").read_text(encoding="utf-8")
    assert "%23" in page
    for url in re.findall(r'href="([^"]+)"', page):
        if url != "https://open-classes.com/":
            assert (out / unquote(url)).is_file(), url
    (w / "lessons" / (order[1]["id"] + ".json")).unlink()
    run("build", w, tmp / "incomplete", code=2)
    partial = tmp / "partial"
    run("build", w, partial, "--partial")
    assert len(run("inspect", partial / "课程包.ridoc")["lessons"]) == 1


def papers(tmp):
    w = tmp / "papers"
    sources = tmp / "inputs"
    sources.mkdir()
    for i in range(4):
        put(
            sources / f"{2023 + i}.txt",
            "".join(f"{j}. Add {0 if j == 1 else i * 25 + j} and 3.\n" for j in range(1, 26)),
        )
    run("discover", w, "--purpose", "personal", sources, "--mode", "problems", "--brief", "Study the four papers.")
    q = run("queue", w)
    assert q["count"] == q["pending"] == 100 and len(q["next"]) == 12 and len(q["similar"]) == 3, q
    assert len(run("queue", w, "--limit", "8")["next"]) == 8
    data = get(w / "problems.json")
    rows = data["questions"]
    for i, r in enumerate(rows):
        if i and i % 25 == 0:
            r.update(use="duplicate", duplicate_of=rows[0]["id"], reason="Same two operands")
            continue
        n = int(r["prompt"].split("Add ")[1].split()[0])
        r.update(
            skills=["sum", "diff"] if i == 98 else ["sum"],
            difficulty=1,
            parts=["Compute", "Verify"],
            tags=["addition"],
            cue="Two amounts",
            trap="Missing one term",
            solutions=[
                dict(
                    method="Add",
                    idea="Count three more",
                    answer=str(n + 3),
                    verify=f"{n + 3}-3={n}",
                )
            ],
        )
    decision = dict(
        title="Pricing",
        mode="problems",
        reviewed=q["sources_to_read"],
        practice_size=4,
        design=blueprint(),
    )
    put(w / "problems.json", data)
    assert arrange(w, **decision)["lessons"] > 20
    layout = get(w / "course-map.json")
    index = layout["question_index"]
    assert len(index) == 100 and index[rows[25]["id"]]["duplicate_of"] == rows[0]["id"]
    assert index[rows[98]["id"]]["kind"] == "transfer"
    assert layout["lessons"][-1]["design"]["kind"] == "assessment"
    assert layout["lessons"][0]["tags"] == ["Fixed fees", "Cost", "addition"]
    rows[0]["tags"] = "invalid array"
    put(w / "problems.json", data)
    arrange(w, 2, **decision)
    rows.pop(0)
    put(w / "problems.json", data)
    run("queue", w, code=2)


if __name__ == "__main__":
    with TemporaryDirectory() as path:
        papers(Path(path))
        goal(Path(path))
    print(
        "Verified 100 inputs, bounded batches, deduplication, progression, tags and partial delivery."
    )
