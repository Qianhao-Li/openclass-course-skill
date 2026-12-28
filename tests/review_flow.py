"""Exercise the review protocol against synthetic material, including rejection and resumption."""

from pathlib import Path
from tempfile import TemporaryDirectory

from planning import arrange, draft, get, put, run
from review_fixture import request, submit_inventory


def exercise(tmp):
    w = tmp / "w"
    put(tmp / "sample.md", "# Examples\n## A\nTwo plus two\n## B\nThree plus three\n")
    run("discover", w, "--purpose", "personal", tmp / "sample.md", "--brief", "Show the reasoning")
    assert arrange(w)["lessons"] == 2
    draft(w)
    k, k2 = [s["id"] for s in get(w / "plan.json")["lessons"]]
    d = w / "lessons" / (k + ".json")
    data = get(d)
    data["sections"][0]["lecture"]["text"] = "The sum is $2+2=5$."
    put(d, data)
    run("check", w)
    run("build", w, tmp / "premature", code=2)
    run("build", w, tmp / "premature", "--partial", code=2)
    assert not (tmp / "premature").exists()
    q, inv = request(w, k)
    assert run("status", w)["reviews"][k] == "awaiting_inventory"
    for patch in [
        {"reviewer": "test-writer"},
        {"entries": []},
        {"read": []},
        {"request": "old"},
    ]:
        put(q / "bad.json", {**inv, **patch})
        run("inventory", w, k, q / "bad.json", code=2)
    run("record", w, k, q / "bad.json", code=2)
    report = submit_inventory(w, k, q, inv)
    assert run("status", w)["reviews"][k] == "awaiting_review"
    run("inventory", w, k, q / "test-inventory.json", code=2)
    issues = [
        {"category": "wrong_answers", "where": "§1", "issue": "2+2 is four", "fix": "Recalculate"}
    ]
    for patch in [
        {"status": "revise"},
        {"findings": issues},
        {"coverage": {}},
        {"items": {}},
        {"sections": {}},
        {"inventory_sha256": "zzz"},
        {"reviewer": "other"},
        {"checks": {}},
        {"coverage": {"exercise": {"sections": [2], "evidence": "wrong section"}}},
    ]:
        put(q / "bad.json", {**report, **patch})
        run("record", w, k, q / "bad.json", code=2)
    put(q / "rejected.json", {**report, "status": "revise", "findings": issues})
    assert run("record", w, k, q / "rejected.json")["status"] == "revise"
    run(
        "review",
        w,
        k,
        "--author",
        "test-writer",
        "--subject",
        "math",
        "--response",
        "unchanged",
        code=2,
    )
    assert run("status", w)["reviews"][k] == "revise"
    data["sections"][0]["lecture"]["text"] = "Two pairs make $2+2=4$."
    put(d, data)
    assert run("status", w)["reviews"][k] == "stale"
    q, inv = request(w, k, "Recomputed both pairs.")
    revised = submit_inventory(w, k, q, inv)
    assert "1.1" in revised["resolved"]
    for bad in [report, {**revised, "resolved": {}}, {**revised, "resolved": {"1.1": ""}}]:
        put(q / "bad.json", bad)
        run("record", w, k, q / "bad.json", code=2)
    put(q / "revised.json", revised)
    run("record", w, k, q / "revised.json")
    run("record", w, k, q / "revised.json", code=2)
    assert run("status", w)["approved"] == [k]
    run("build", w, tmp / "incomplete", code=2)
    run("build", w, tmp / "subset", "--partial")
    assert get(tmp / "subset/课程目录.json")["remaining"] == [k2]
    path = w / "checks" / k / "preview.html"
    path.write_text("outdated")
    assert run("status", w)["reviews"][k] == "stale"
    run("build", w, tmp / "tampered", "--partial", code=2)
    assert len(get(q / "history.json")) == 2
    print("Verified independent inventory, repair, re-review, partial builds and stale versions.")


def exercise_visuals(tmp):
    w = tmp / "visuals"
    put(
        tmp / "model.md",
        "# Model\n## Trial\nChange x and compare readings. Explore sensor contact.\n",
    )
    run("discover", w, "--purpose", "personal", tmp / "model.md", "--brief", "Explore y = 2x")
    assert arrange(w)["lessons"] == 1
    draft(w)
    k = get(w / "plan.json")["lessons"][0]["id"]
    path = w / "lessons" / (k + ".json")
    d = get(path)
    roles = ["interaction", "relation", "chart"]
    q, inv = request(w, k)
    assert "visual_index" not in get(q / "sources-only.json")
    row = inv["entries"][0]
    for invalid in (None, ["video"], ["chart", "chart"]):
        row["visual_needs"] = invalid
        put(q / "bad.json", inv)
        run("inventory", w, k, q / "bad.json", code=2)
    row["visual_needs"] = roles
    report = submit_inventory(w, k, q, inv)
    put(q / "missing.json", report)
    run("record", w, k, q / "missing.json", code=2)
    report["status"] = "revise"
    report["findings"] = [
        {
            "category": "visual_issues",
            "where": "§1",
            "issue": "No visuals",
            "fix": "Add controls and chart",
        }
    ]
    put(q / "revise.json", report)
    run("record", w, k, q / "revise.json")

    section = d["sections"][0]
    section["body"] = "Change x.\n\n[[visual:trial]]\n\nCompare the points.\n\n[[visual:plot]]"
    d["sections"].append(
        dict(
            section,
            title="Contact",
            body="Before contact the probe is unloaded. On contact it bends.",
        )
    )
    d["review_note"] = (
        "§2 shows contact states. A reduced contact model still needs unmeasured forces."
    )
    info = {"title": "Doubling", "description": "Read y.", "purpose": "Check the ratio."}
    d["visuals"] = {
        "trial": dict(
            info,
            engine="parameter",
            payload={
                "input": {"label": "x", "min": 0, "max": 4, "initial": 1, "step": 1},
                "outputs": [{"label": "y", "expression": "2*x"}],
            },
        ),
        "plot": dict(
            info,
            engine="echarts",
            payload={
                "xAxis": {"type": "value"},
                "yAxis": {"type": "value"},
                "series": [{"type": "line", "data": [[x, 2 * x] for x in range(5)]}],
            },
        ),
    }
    put(path, d)
    q, inv = request(w, k, "Added slider and graph.")
    inv["entries"][0]["visual_needs"] = roles
    inv["entries"].append(dict(inv["entries"][0], label="complex", visual_needs=["interaction"]))
    report = submit_inventory(w, k, q, inv)
    exception = {
        "reason": "Simplified model still lacks contact forces",
        "fallback": "§2 snapshots",
    }
    report["coverage"]["complex"].update(sections=[2], visuals={"interaction": exception})
    trial = report["coverage"]["exercise"]
    links = {"interaction": ["trial"], "relation": ["plot"], "chart": ["plot"]}
    for patch in [
        {"visuals": {}},
        {"visuals": {**links, "interaction": ["plot"]}},
        {"visuals": {**links, "interaction": {"reason": "missing fallback"}}},
        {"visuals": {**links, "relation": ["trial"]}},
        {"visuals": {**links, "chart": ["absent"]}},
        {"visuals": {**links, "chart": exception}},
        {"visuals": {**links, "relation": exception}},
        {"visuals": links, "sections": [2]},
    ]:
        bad = {**report["coverage"], "exercise": {**trial, **patch}}
        put(q / "bad.json", {**report, "coverage": bad})
        run("record", w, k, q / "bad.json", code=2)
    trial["visuals"] = links
    put(q / "accepted.json", report)
    run("record", w, k, q / "accepted.json")
    assert run("status", w)["approved"] == [k]
    run("build", w, tmp / "visual-course")
    print(
        "Verified missing visuals, shared chart, control, section links and interaction-only exception."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
        exercise_visuals(Path(folder))
