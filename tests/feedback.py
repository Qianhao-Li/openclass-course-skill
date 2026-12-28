"""Select each answer and check the specific explanation in the offline viewer."""

import json
import os
import re
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]


def exercise(root):
    import native

    def verify(data):
        block, files, report = native.visual(root, BASE, data, "quiz")
        native.retained_views(
            root,
            SimpleNamespace(assets=files),
            SimpleNamespace(content_json={"content": [block]}),
            {"quiz": report},
        )
        return report["viewports"]

    doc = (BASE / "references/visuals.md").read_text(encoding="utf-8")
    specs = [json.loads(s) for s in re.findall(r"```json\n(.*?)\n```", doc, re.DOTALL)]
    quiz = next(s for s in specs if s.get("payload", {}).get("kind") == "quiz")
    question = quiz["payload"]["questions"][0]
    assert len(question["choices"]) == 3
    feedback = question["choice_feedback"]
    os.environ["OPENCLASS_NARROW"] = "1"
    for view in verify(quiz):
        assert not view["overflow"]
        attempts = view["attempts"]
        assert len(attempts) == 3 and attempts[-1]["score"].endswith("1 / 1")
        selected = []
        for attempt in attempts:
            choice = attempt["selected"][0]
            selected.append(choice)
            detail = attempt["feedback"][0]
            assert question["explanation"] in detail and feedback[choice] in detail
            assert all(x not in detail for i, x in enumerate(feedback) if i != choice)
        assert sorted(selected) == [0, 1, 2]

    # Earlier course assets only have a shared explanation.
    legacy = deepcopy(quiz)
    del legacy["payload"]["questions"][0]["choice_feedback"]
    assert all(len(v["attempts"]) == 2 for v in verify(legacy))
    bad = deepcopy(quiz)
    bad["payload"]["questions"][0]["choice_feedback"].pop()
    try:
        verify(bad)
    except ValueError as exc:
        assert "渲染异常" in str(exc) or "choice_feedback" in str(exc)
    else:
        raise AssertionError("Incomplete feedback was accepted")
    print("Every choice, shared explanation, retry and legacy quiz passed.")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(BASE / "scripts"))
    from course import runtime

    studio = runtime()
    if Path(sys.prefix).resolve() != (studio / ".venv").resolve():
        python = str(studio / ".venv/bin/python")
        os.execv(python, [python, "-B", str(Path(__file__).resolve())])
    sys.path.insert(0, str(studio / "apps/api"))
    exercise(studio)
