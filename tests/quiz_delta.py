"""Exercise isolated hint review on an actual rendered non-exam lesson."""

from pathlib import Path
from tempfile import TemporaryDirectory

from design import blueprint
from flow import flow
from planning import arrange, get, put, run
from review_fixture import deepened, prepared


def exercise(tmp):
    w = tmp / "fees"
    run(
        "discover",
        w,
        "--mode",
        "goal",
        "--brief",
        "Add two fees",
        "--purpose",
        "personal",
    )
    arrange(w, title="Fees", mode="goal", design=blueprint())
    k = get(w / "plan.json")["lessons"][0]["id"]
    prepared(
        w, k, visuals={"try": dict(interactive=True, action="Select", expected="Retry")}
    )
    q = w / "reviews" / k
    board = w / "boards" / (k + ".json")
    put(
        board.with_suffix(".md"),
        "# Fees\n\n## Add\n\nFind 3+2. Total cost is five.\n\n"
        "## Check\n\nTest the sum.\n\n[[visual:try]]\n\n### Retry\n\nAdd the other fee.\n\n## Use\n\nKeep both fees.",
    )
    quiz = dict(
        preset="quiz",
        locale="en",
        title="Quick check",
        description="Select the total.",
        purpose="Check both fees.",
        questions=[
            ["Total for 3 plus 2?", ["3", "5"], 1, "3+2=5.", ["Add both amounts.", ""]]
        ],
    )
    data = {"teaching_level": 2, "visuals": {"try": quiz}}
    put(board, data)
    deepened(w, k, "Total cost", visuals={"try": "Test the sum."})
    path = tmp / "input.json"

    def request():
        put(board, data)
        guide = flow("guide", w, k)
        assert guide["start_at_choices"]["2"] == ["Retry"]
        talk = dict(
            guide_sha256=guide["guide_sha256"],
            teaching_language="en",
            summary="Two fees.",
            lectures=[
                [1, [1], "Add the fees to obtain five."],
                [2, [1], "Select the sum of the two fees."],
                [2, [1], "Remember to add the other fee.", "Retry"],
                [3, [1], "Retain each expense."],
            ],
            closing="Add all fees.",
        )
        put(path, talk)
        readback = flow("talk", w, k, path)
        assert "shared_locations" not in readback
        if (w / "questions" / (k + ".json")).exists():
            put(path, {"lecture_sha256": readback["lecture_sha256"], "questions": []})
            flow("questions", w, k, path)
        assert get(w / "lessons" / (k + ".json"))["lectures"][2]["start_at"] == "Retry"
        flags = (
            ["--response", "Inspect new feedback"]
            if (q / "history.json").exists()
            else []
        )
        return flow("submit", w, k, "--author", "demo-author", *flags)

    assert not request().get("focus")
    inv = get(q / "sources-only.json")["inventory_template"]
    inv.update(
        reviewer="fixture-review",
        entries=[dict(label="Fees", ref=0, location="assignment", expected="Five")],
    )
    put(path, inv)
    flow("inventory", w, k, path)
    flow("packet", w, k, "--short")

    def evidence():
        form = get(q / "brief-form.json")
        form["status"] = "pass"
        for name in ("sections", "visuals", "checks"):
            for key in form[name]:
                form[name][key] = "Fixture evidence " + key
        return form

    form = evidence()
    form["coverage"]["1"] = [1, 2, 3]
    form["dependencies"] = dict(
        roots=[1], edges=[[1, 2], [2, 3]], reason="Use both fees."
    )
    put(path, form)
    flow("decide", w, k, path)
    question = quiz["questions"][0]
    question[-1][0] = "The second fee of 2 is missing."
    req = request()
    scope = req.get("focus")
    assert scope and scope["feedback_only"] and scope["units"] == [2], req
    assert scope["context"] == [1, 3] and scope["coverage"] == [1]
    flow("focus", w, k, "--reviewer", "fixture-next")
    d = get(q / "brief.json")
    assert d["previous_feedback"]["try"][0] == [1, 1, "Add both amounts."]
    assert d["claim_links"]["1"]["sections"] == [1, 2, 3]
    f = evidence()
    f["confirm_scope"] = "Check the second fee."
    put(path, f)
    flow("decide", w, k, path, ok=False)
    f["coverage"]["1"] = "New hint confirms the missing amount."
    put(path, f)
    flow("decide", w, k, path)
    result = get(q / "history.json")[-1]["report"]["coverage"]["Fees"]
    assert result["sections"] == [1, 2, 3] and result["evidence"] == f["coverage"]["1"]
    digest = run("listen", w, k)["lecture_sha256"]
    lecture_path = w / "lessons" / (k + ".json")
    qpath = w / "questions" / (k + ".json")
    put(path, {"lecture_sha256": digest, "questions": []})
    flow("questions", w, k, path)
    old_bytes = lecture_path.read_bytes(), qpath.read_bytes()
    for invalid in (
        {"positions": [[3, None]]},
        {"positions": [[3, "Unlisted"]], "keep_followups": True},
        {"positions": [[3, None]], "keep_followups": True, "lecture_sha256": "wrong"},
        {"positions": [[2, "Retry"]], "keep_followups": True},
    ):
        put(path, {"lecture_sha256": digest, **invalid})
        flow("locate", w, k, path, ok=False)
        assert (lecture_path.read_bytes(), qpath.read_bytes()) == old_bytes
    for i, title in enumerate([None, "Retry"]):
        put(
            path,
            dict(lecture_sha256=digest, positions=[[3, title]], keep_followups=True),
        )
        moved = flow("locate", w, k, path)
        digest = moved["lecture_sha256"]
        assert digest == get(qpath)["lecture_sha256"]
        assert get(lecture_path)["lectures"][2].get("start_at") == title
        req = flow(
            "submit", w, k, "--author", "demo-author", "--response", "Inspect locator"
        )
        assert req["focus"]["locations_only"] and req["focus"]["units"] == [2], req
        flow("focus", w, k, "--reviewer", "locator-ref-" + str(i))
        audit = get(q / "brief.json")
        assert audit["anchor_changes"]["2"]["new"][1][0] == title
        fixed = evidence()
        fixed["confirm_scope"] = "Only changed the start of the retry explanation."
        fixed["coverage"]["1"] = "The sum and the reasoning remain unchanged."
        if title is None:
            assert "3" in req["locator_alerts"] and audit["routes"]["shared"]["3"][
                "choices"
            ] == ["Retry"]
            fixed["locator_notes"]["3"] = (
                "Same target for the retry. A separate heading exists."
            )
            fixed.update(
                status="revise",
                findings=[
                    dict(
                        category="other_issues",
                        where="2",
                        issue="Repeat target",
                        fix="Target Retry",
                        isolated_units=[2],
                    )
                ],
            )
        else:
            assert fixed["resolved"]
            fixed["resolved"] = {k: "Retry heading selected" for k in fixed["resolved"]}
        put(path, fixed)
        flow("decide", w, k, path)
    assert run("status", w)["reviews"][k] == "pass"
    question[3] = "Three plus two equals five."
    question[-1][0] = "Include the second charge."
    assert not request().get("focus")
    print(
        "Verified isolated retry hints, preserved claims, missing evidence and explanation edits."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
