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


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
