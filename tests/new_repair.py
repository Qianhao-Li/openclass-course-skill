"""Disposable, source-free English lessons. Exercise detection, rollback and explicit review."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from design import blueprint
from flow import flow
from planning import arrange, get, put, run
from review_fixture import deepened, prepared


def main(tmp):
    w = tmp / "edit"
    run(
        "discover",
        w,
        "--mode",
        "goal",
        "--brief",
        "Include two fees",
        "--purpose",
        "personal",
    )
    arrange(w, title="Fees", mode="goal", design=blueprint())
    k = get(w / "plan.json")["lessons"][0]["id"]
    q = w / "reviews" / k
    prepared(
        w,
        k,
        visuals={
            "plot": dict(
                interactive=True, action="Select a category", expected="View total"
            )
        },
    )
    src = tmp / "fields.json"
    meta = w / "boards" / (k + ".json")
    put(
        meta.with_suffix(".md"),
        "# Fees\n\n## Calculation\n\nAdd the two fees.\n\n[[visual:plot]]\n\n## Apply\n\nUse the total cost.\n\n## Check\n\nVerify the fees.",
    )
    put(
        meta,
        dict(
            visuals={
                "plot": dict(
                    preset="bar",
                    title="Fees by plan",
                    description="Both bars show the sum.",
                    purpose="Compare totals.",
                    labels=["Small", "Large"],
                    values=[5, 9],
                    name="Cost",
                )
            }
        ),
    )
    deepened(w, k, "Add the two fees.", visuals={"plot": "Add the two fees."})
    g = flow("guide", w, k)
    talk = dict(
        guide_sha256=g["guide_sha256"],
        summary="Two fees",
        teaching_language="en",
        lectures=[
            [1, [1], "Add three to two. The total is five."],
            [2, [1], "Now use the total."],
            [3, [1], "Recheck fees."],
        ],
        closing="Two components contribute.",
    )
    put(src, talk)
    reply = flow("talk", w, k, src)
    put(
        src,
        dict(
            lecture_sha256=reply["lecture_sha256"],
            questions=[
                dict(
                    unit=2,
                    basis="Now use the total.",
                    ask="What about taxes?",
                    answer="Include a separate tax only if it applies.",
                    value="Distinguish a third, optional disbursement.",
                )
            ],
        ),
    )
    flow("questions", w, k, src)
    put(src, [dict(unit=1, quote="Add the two fees.", expr="3+2", rows=[[5]])])
    flow("verify", w, k, src)
    flow("submit", w, k, "--author", "writer")
    inv = get(q / "sources-only.json")["inventory_template"]
    inv.update(
        reviewer="reviewer-a",
        entries=[dict(label="Fees", ref=0, location="question", expected="five")],
    )
    put(src, inv)
    flow("inventory", w, k, src)
    flow("packet", w, k, "--short")
    patch = dict(
        kind="caption",
        visual="plot",
        old="Both bars show the sum.",
        new="Each bar shows a different plan.",
    )

    def evidence():
        f = get(q / "brief-form.json")
        for field in ("sections", "visuals", "checks", "questions", "resolved"):
            for name in f[field]:
                f[field][name] = "Synthetic evidence " + name
        return f

    f = evidence()
    f.update(
        status="revise",
        dependencies=dict(
            roots=[1], edges=[[1, 2], [2, 3]], reason="Prices feed the verification."
        ),
        findings=[
            dict(
                category="visual_issues",
                where="Chart note",
                issue="Unclear caption",
                fix=patch["new"],
                patch=patch,
                isolated_units=[1],
                caption_scope="Only the instruction changes; no data or conclusions affected.",
            )
        ],
    )
    f["coverage"]["1"] = [1, 2, 3]
    put(src, f)
    flow("decide", w, k, src)
    ticket = flow("repair", w, k)
    plan = get(Path(ticket["form"]))
    assert plan["edits"] == [patch]
    files = [
        meta,
        meta.with_suffix(".md"),
        w / "guides" / (k + ".json"),
        w / "lessons" / (k + ".json"),
        w / "questions" / (k + ".json"),
        q / "history.json",
    ]
    saved = [p.read_bytes() for p in files]

    def rejected(edit):
        put(src, edit)
        flow("repair", w, k, "--apply", src, ok=False)
        assert [p.read_bytes() for p in files] == saved

    rejected(plan)
    plan.update(confirmed=True, response="Check display, lecture and follow-up.")
    rejected(dict(plan, baseline="stale"))
    rejected(dict(plan, edits=[dict(patch, old="wrong")]))
    rejected(
        dict(
            plan,
            edits=[
                dict(
                    kind="lecture",
                    lecture=2,
                    old="Now use the total.",
                    new="Change the basis.",
                )
            ],
        )
    )
    rejected(
        dict(
            plan,
            edits=[
                dict(
                    kind="board",
                    unit=1,
                    old="Add the two fees.",
                    new="Alter the checked quote.",
                )
            ],
        )
    )
    rejected(
        dict(
            plan,
            edits=[
                dict(
                    kind="board",
                    unit=2,
                    old="Use the total cost.",
                    new="## Unplanned heading\n\nExtra.",
                )
            ],
        )
    )
    rejected(dict(plan, edits=[dict(kind="locate", lecture=2, title="No")]))
    rejected(dict(plan, edits=[dict(patch, filename="../../file")]))
    put(src, plan)
    assert flow("repair", w, k, "--apply", src)["next"] == "submit"
    assert run("status", w)["reviews"][k] == "stale"
    flow("repair", w, k, "--apply", src, ok=False)
    need = flow("submit", w, k, "--author", "writer", "--response", plan["response"])
    assert need["focus"] and need["focus"]["caption_only"], need
    flow("focus", w, k, "--reviewer", "reviewer-b")
    brief = get(q / "brief.json")
    assert len(brief["units"]) == 1 and len(brief["context_index"]) == 2
    assert "total cost." in flow("detail", w, k, 2)["sections"][0]["body"]
    flow("detail", w, k, 4, ok=False)
    updated = evidence()
    updated["status"] = "pass"
    updated["coverage"]["1"] = "Verified the corrected caption."
    put(src, updated)
    flow("decide", w, k, src, ok=False)
    updated["confirm_scope"] = (
        "The displayed category label is independent of the amounts."
    )
    put(src, updated)
    flow("decide", w, k, src)
    assert run("status", w)["reviews"][k] == "pass"
    # An ordinary data change, even at the same location, must not inherit a decision.
    changed = deepcopy(get(meta))
    changed["visuals"]["plot"]["values"][1] = 14
    put(meta, changed)
    g = flow("guide", w, k)
    talk["guide_sha256"] = g["guide_sha256"]
    put(src, talk)
    reply = flow("talk", w, k, src)
    qs = get(w / "questions" / (k + ".json"))
    qs["lecture_sha256"] = reply["lecture_sha256"]
    put(src, qs)
    flow("questions", w, k, src)
    assert not flow(
        "submit", w, k, "--author", "writer", "--response", "Price changed"
    )["focus"]
    print(
        "Verified explicit patch, stale inputs, rollback, altered quotes, follow-ups, escalation and signed caption context."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as dst:
        main(Path(dst))
