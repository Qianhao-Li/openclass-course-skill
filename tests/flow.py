"""A disposable non-exam example and a regression test for reuse and invalidation."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from design import blueprint
from planning import CLI, arrange, get, put, run
from review_fixture import deepened, prepared, submit_inventory


def flow(*args, ok=True):
    r = subprocess.run(
        [sys.executable, "-B", str(CLI.with_name("flow.py")), *map(str, args)],
        capture_output=True,
        text=True,
        timeout=250,
    )
    assert (not r.returncode) == ok, (r.stdout[-300:], r.stderr[-1200:])
    return json.loads(r.stdout) if ok else None


def exercise(tmp):
    w = tmp / "work"
    run(
        "discover", w, "--purpose", "personal", "--mode", "goal", "--brief", "Compare energy costs."
    )
    arrange(w, title="Compare", mode="goal", design=blueprint())
    k = get(w / "plan.json")["lessons"][0]["id"]
    stem = k + ".json"
    src = flow("start", w, k)
    assert src["items"] == ["total"]
    (w / "authoring" / k / "preparation.json").unlink()
    prepared(
        w,
        k,
        visuals={"read": {"interactive": True, "action": "Move slider", "expected": "Read output"}},
    )
    put(
        w / "boards" / (k + ".md"),
        "# Costs\n\n## Start\n\nFind 3+2. Add three to two and get five.\n\n[[visual:read]]\n\n## Compare\n\nAt zero the reciprocal is undefined.\n\n[[visual:try]]",
    )
    v = {
        "title": "Try an input",
        "description": "Read the squared value.",
        "purpose": "Check signs.",
    }
    put(
        w / "boards" / stem,
        {
            "visuals": {
                "read": {
                    **v,
                    "preset": "slider",
                    "input": ["Change", -2, 2, 1, -1],
                    "checkpoints": [[-2, [-0.5, 4]], [0, [None, 0]], [1, [1, 1]]],
                    "outputs": [["Reciprocal", "1/x"], ["Square", "x^2"]],
                },
                "try": {
                    **v,
                    "preset": "quiz",
                    "locale": "en",
                    "questions": [
                        [
                            "What is the square of -1?",
                            ["-1", "1"],
                            1,
                            "A negative times a negative is positive.",
                            ["Check both factors.", ""],
                        ]
                    ],
                },
            }
        },
    )
    a = flow("draft", w, k)
    assert len(a["outline"]) == 2
    assert a["read"]["figures"][0]["sliders"][0]["reset"]
    assert flow("observe", w, k) == a["read"]
    deepened(w, k, "Find 3+2.", visuals={"read": "Add three", "try": "At zero"})
    guide = flow("guide", w, k)
    v = {
        "guide_sha256": guide["guide_sha256"],
        "summary": "Verify inputs",
        "teaching_language": "en",
        "lectures": [
            [1, [1], "Look at the two charges $a,b$. Together they cost five."],
            [2, [], "The sign changes across zero, but no quotient exists at zero."],
        ],
        "closing": "Check the sign and exclude zero.",
    }
    srcfile = tmp / "talk.json"
    put(srcfile, v)
    listen = flow("talk", w, k, srcfile)
    script = get(w / "lessons" / stem)
    assert script["lectures"][1]["request"] == "Continue to the next section."
    put(srcfile, {**v, "lectures": [[2, [], "Out of order."]]})
    flow("talk", w, k, srcfile, ok=False)
    assert get(w / "lessons" / stem) == script
    put(srcfile, {"lecture_sha256": "stale", "questions": []})
    flow("questions", w, k, srcfile, ok=False)
    put(srcfile, {"lecture_sha256": listen["lecture_sha256"], "questions": []})
    flow("questions", w, k, srcfile)
    r = flow("batch", w, k, "--jobs", "1")
    assert not r["errors"]
    f = w / "checks" / k / "check.json"
    proof = get(f)
    assert proof["playback"]["views"][0]["frames"][0]["sliders"][0]["verified"] == 3
    ts = f.stat().st_mtime_ns
    assert proof["playback"]["locations"] == 2
    assert proof["chat_math"] == 1 and proof["playback"]["formulas"] == 1
    assert proof["playback"]["views"][0]["frames"][0]["sliders"][0]["samples"][2][1] == ["—", "0"]
    assert flow("batch", w, k)["checked"] == 1 and f.stat().st_mtime_ns == ts
    q = w / "reviews" / k

    def evaluate(change=None):
        args = ["submit", w, k, "--author", "synthetic-a"]
        if change:
            args.extend(["--response", change])
        out = flow(*args)
        assert out["status"] == "awaiting_inventory"
        flow("packet", w, k, ok=False)
        inv = get(q / "sources-only.json")["inventory_template"]
        inv["reviewer"] = "synthetic-r"
        inv["entries"][0].update(label="test", location="fixture", expected="five")
        blind = q / "inventory-check.json"
        inv["entries"][0]["visual_needs"] = ["chart"]
        put(blind, inv)
        flow("inventory", w, k, blind, "--preview", ok=False)
        inv["entries"][0]["visual_needs"] = []
        put(blind, inv)
        assert flow("inventory", w, k, blind, "--preview")["required_components"] == []
        assert not (q / "form.json").exists() or get(q / "form.json")["request"] != inv["request"]
        report = submit_inventory(w, k, q, inv)
        pack = flow("packet", w, k)
        assert len(get(q / "reading.json")["units"]) == 2
        assert get(q / "form.json")["items"] == {"total": [1]}
        return pack["impact"], report

    scope, report = evaluate()
    assert scope["scope"] == "full"
    put(srcfile, report)
    flow("report", w, k, srcfile)
    # Change a source request that v2 deterministically maps to the identical rendered request.
    script["lectures"][1]["request"] = "Please continue."
    put(w / "lessons" / stem, script)
    (w / "questions" / stem).unlink()
    scope, report = evaluate("Check the fixed navigation.")
    assert scope["scope"] == "presentation", scope
    report["checks"]["subject_reasoning"] = ""
    put(srcfile, report)
    flow("report", w, k, srcfile, ok=False)
    flow("report", w, k, srcfile, "--reuse")
    script["lectures"][1]["text"] += " Recheck both neighbouring inputs."
    put(w / "lessons" / stem, script)
    scope, report = evaluate("Added an input check.")
    assert scope["scope"] == "content" and scope["units"]["talk"] == [2]
    assert not get(q / "reuse.json")["evidence"]
    put(srcfile, report)
    flow("report", w, k, srcfile, "--reuse", ok=False)
    print(
        "Scoped evidence, slider boundary, feedback, navigation, rollback and invalidation verified."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        exercise(Path(d))
