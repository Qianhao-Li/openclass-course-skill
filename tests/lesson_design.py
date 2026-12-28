"""New guided lessons keep private planning, draft evidence and learner dialogue separate."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from design import blueprint
from planning import arrange, get, put, run
from review_fixture import prepared, request, submit_inventory


def exercise(tmp):
    w = tmp / "goal"
    run("discover", w, "--purpose", "personal", "--mode", "goal", "--brief", "Compare two prices.")
    arrange(w, title="Plans", mode="goal", design=blueprint())
    key, other, *_ = [row["id"] for row in get(w / "plan.json")["lessons"]]
    dirs = w / "authoring" / key
    assert run("status", w)["remaining"][key] == "prepare"
    board = w / "boards" / (key + ".md")
    sidecar = board.with_suffix(".json")
    plan = prepared(
        w,
        key,
        visuals={
            "fee": {
                "interactive": True,
                "action": "Set the count to zero.",
                "expected": "The fixed charge remains.",
            }
        },
    )
    before = dirs / "preparation.json"
    for bad in (
        {"route": []},
        {"outcome": ""},
        {"task_sha256": "other"},
        {"transfer": {"criterion": "x"}},
        {"route": [{"items": ["foreign"], "basis": "Given numbers", "teach": "Add"}]},
    ):
        put(before, {**plan, **bad})
        run("prepare", w, key, code=2)
    put(before, plan)
    assert run("status", w)["remaining"][key] == "write_board"
    put(board, "# Costs\n\nPRIVATE_DRAFT. Three plus two is five.")
    assert run("status", w)["remaining"][key] == "deepen"
    run("guide", w, key, code=2)
    initial = run("deepen", w, key)
    assert "PRIVATE_DRAFT" in Path(initial["preview"]).read_text()
    assert not (w / "guides" / (key + ".json")).exists()
    sheet = dirs / "deepening.json"
    notes = get(sheet)
    run("guide", w, key, code=2)
    notes.update(
        revision="PRIVATE_EDITS Add fixed and per-use cases and a comparison.",
        first_read={"excerpt": "fixed charge", "evidence": "Zero purchases still require three."},
        revision_use={
            "excerpt": "Two uses",
            "evidence": "Look up the per-use charge before adding.",
        },
        transfer={"excerpt": "At zero", "evidence": "At zero, the variable part vanishes."},
    )
    put(sheet, notes)
    put(
        board,
        "# Costs\n\n## Table\n\nA fixed charge of 3. Two uses cost 7.\n\n## Change\n\nAt zero the fixed charge remains.",
    )
    run("guide", w, key, code=2)  # planned diagram missing
    put(board, board.read_text() + "\n\n[[visual:fee]]")
    customer = {
        "title": "Count uses",
        "description": "Set the count to zero.",
        "purpose": "Separate fixed and variable charges.",
        "engine": "parameter",
        "payload": {
            "input": {"label": "Count", "initial": 2, "min": 0, "max": 5, "step": 1},
            "outputs": [{"label": "Total", "expression": "3+2*x", "digits": 0}],
        },
    }
    put(sidecar, {"visuals": {"fee": customer}})
    assert run("deepen", w, key)["draft_sha256"] == initial["draft_sha256"]
    assert get(sheet) == notes
    assert "PRIVATE_DRAFT" in Path(initial["preview"]).read_text()
    run("guide", w, key, code=2)
    notes["visuals"] = {"fee": {"excerpt": "Two uses", "evidence": "Zero costs three."}}
    put(sheet, notes)
    run("guide", w, key, code=2)  # visual evidence must be local
    notes["visuals"]["fee"]["excerpt"] = "At zero"
    for bad in (
        {"draft_sha256": "other"},
        {"transfer": {"excerpt": "not on board", "evidence": "trial"}},
        {"revision": ""},
        {"first_read": {"excerpt": "[[visual:fee]]", "evidence": "marker"}},
    ):
        put(sheet, {**notes, **bad})
        run("guide", w, key, code=2)
    put(sheet, notes)
    # A static diagram never satisfies an interaction agreed during preparation.
    static = {**customer, "engine": "mermaid", "payload": "graph LR\nA-->B"}
    put(sidecar, {"visuals": {"fee": static}})
    run("guide", w, key, code=2)
    put(sidecar, {"visuals": {"fee": customer}})
    final = run("guide", w, key)
    assert final["workshop"]["revised"]
    assert final["workshop"]["anchors"] == {"first_read": 1, "revision_use": 1, "transfer": 2}
    assert "PRIVATE_" not in Path(final["preview"]).read_text()
    status = run("status", w)
    assert status["remaining"][other] == "prepare"
    assert status["remaining"][key] == "write_dialogue"
    path = w / "lessons" / (key + ".json")
    put(
        path,
        {
            "teaching_language": "en",
            "summary": "Check a price plan.",
            "guide_sha256": final["guide_sha256"],
            "lectures": [
                {
                    "unit": 1,
                    "request": "Start with the two charges.",
                    "text": "Read “What is the charge?” Add the fixed three and two for each use.",
                    "items": get(w / "tasks" / path.name)["items"],
                },
                {
                    "unit": 2,
                    "request": "Please continue.",
                    "text": "Slide to zero. The cost stays at three.",
                    "items": [],
                },
            ],
            "closing": {
                "request": "How should I check?",
                "text": "Set the count to zero to identify the fixed part.",
            },
        },
    )
    run("listen", w, key)
    for p, valid, change in [
        (before, plan, {"difficulty": "Altered"}),
        (sheet, notes, {"revision": "Different evidence"}),
    ]:
        put(p, {**valid, **change})
        run("listen", w, key, code=2)
        put(p, valid)
    folder, inv = request(w, key)
    assert "challenge" not in get(folder / "sources-only.json")
    report = submit_inventory(w, key, folder, inv)
    pending = get(folder / "pending.json")
    assert pending["challenge"] == plan["transfer"]["challenge"]
    assert pending["openings_to_review"] == [{"unit": 1, "turn": 1}]
    assert plan["transfer"]["criterion"] not in str(pending)
    assert "transfer_application" in report["checks"]
    with ZipFile(w / "checks" / key / "lesson.ridoc") as z:
        assert all(b"PRIVATE_" not in z.read(n) for n in z.namelist())
    print(
        "Verified preparation coverage, draft preservation, visual evidence, transfer, privacy and invalidation."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp))
