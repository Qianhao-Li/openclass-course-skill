"""Synthetic data only. Real courses always require an independent reviewer."""

from pathlib import Path
from tempfile import TemporaryDirectory

from design import blueprint
from flow import flow
from planning import arrange, get, put, run
from review_fixture import deepened, prepared


def exercise(tmp):
    w = tmp / "editor"
    run("discover", w, "--mode", "goal", "--brief", "Compare totals", "--purpose", "personal")
    arrange(w, title="Prices", mode="goal", design=blueprint())
    k = get(w / "plan.json")["lessons"][0]["id"]
    q = w / "reviews" / k
    prepared(w, k)
    put(
        w / "boards" / (k + ".md"),
        "# Cost\n\n"
        + "\n\n".join(
            "## Step " + str(x) + "\n\nCost " + str(x) + " plus two." for x in range(1, 8)
        ),
    )
    deepened(w, k, "Cost 1 plus two.")
    guide = flow("guide", w, k)
    source = tmp / "source.json"
    draft = dict(
        guide_sha256=guide["guide_sha256"],
        summary="Estimate",
        teaching_language="en",
        lectures=[
            [i, [1] if i == 1 else [], f"Step {i} computes the total {i + 2}."] for i in range(1, 8)
        ],
        closing="Check the total.",
    )
    put(source, draft)
    flow("talk", w, k, source)
    checks = [dict(unit=1, quote="Cost 1 plus two.", expr="1+2", rows=[[3]])]
    put(source, checks)
    flow("verify", w, k, source)
    bad = [dict(checks[0], rows=[[4]])]
    put(source, bad)
    flow("verify", w, k, source, ok=False)
    assert get(w / "verification" / (k + ".json")) == checks
    flow("submit", w, k, "--author", "writer")
    flow("focus", w, k, "--reviewer", "writer", ok=False)
    inv = get(q / "sources-only.json")["inventory_template"]
    inv["reviewer"] = "external-1"
    inv["entries"] = [
        dict(label=f"price{i}", ref=0, location=f"input{i}", expected=f"value {i + 2}")
        for i in range(1, 8)
    ]
    put(source, inv)
    flow("inventory", w, k, source)
    flow("packet", w, k, "--short")

    def record():
        f = get(q / "brief-form.json")
        f["status"] = "pass"
        for n in f["sections"]:
            f["sections"][n] = "Reviewed price " + n
        for n in f["coverage"]:
            f["coverage"][n] = [int(n)]
        for n in f["checks"]:
            f["checks"][n] = "Test example evidence for " + n
        return f

    first = record()
    first["dependencies"] = {
        "roots": [1],
        "edges": [[2, 4], [4, 6]],
        "reason": "Each application uses the prior result.",
    }
    put(source, first)
    flow("decide", w, k, source)
    assert run("status", w)["reviews"][k] == "pass"

    def change(n):
        draft["lectures"][n - 1][2] += " Check this value."
        put(source, draft)
        flow("talk", w, k, source)
        assert run("status", w)["reviews"][k] == "stale"
        return flow(
            "submit", w, k, "--author", "writer", "--response", "Add check to section " + str(n)
        )

    assert change(2)["focus"]["units"] == [2, 4, 6]
    flow("focus", w, k, "--reviewer", "writer", ok=False)
    assert flow("focus", w, k, "--reviewer", "external-2","--preview")["focus"]["units"]==[2,4,6]
    assert "inventory" not in get(q/"pending.json")
    flow("focus", w, k, "--reviewer", "external-2")
    data = get(q / "brief.json")
    assert data["scope"]["changed"] == [2] and data["scope"]["context"] == [1, 3, 5, 7]
    f = record()
    assert list(f["sections"]) == ["2", "4", "6"]
    put(source, f)
    flow("decide", w, k, source, ok=False)
    f["confirm_scope"] = "Also inspected all referenced neighbours and the recap."
    put(source, dict(f, binding=first["binding"]))
    flow("decide", w, k, source, ok=False)
    put(source, dict(f, sections={"2": "partial"}))
    flow("decide", w, k, source, ok=False)
    put(source, f)
    flow("decide", w, k, source)
    h = get(q / "history.json")
    assert h[0]["report"]["sections"]["3"] == h[1]["report"]["sections"]["3"]
    assert run("status", w)["reviews"][k] == "pass"
    assert change(1)["focus"] is None
    flow("focus", w, k, "--reviewer", "external-3", ok=False)
    print(
        "Verified full, transitive, local and root edits, stale decisions, no self-approval and no skipped units."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        exercise(Path(d))
