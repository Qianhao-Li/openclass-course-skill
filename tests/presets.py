"""Exercise compact components in the real, offline Studio runtime."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
from course import runtime
from presets import expand


def test(root):
    from native import retained_views, visual

    base = {
        "title": "Explore results",
        "description": "Choose a category or a value.",
        "purpose": "Check a prediction.",
    }
    for kind in ("line", "bar", "pie"):
        x = expand(
            {
                **base,
                "preset": kind,
                "labels": ["Alpha", "Bravo", "Charlie"],
                "values": [12, 16, 22],
                "name": "Sales",
            }
        )
        node, assets, stats = visual(root, BASE, x, "target")
        retained_views(
            root,
            SimpleNamespace(assets=assets),
            SimpleNamespace(content_json={"content": [node]}),
            {"target": stats},
        )
        assert len(stats["viewports"][0]["chart_checks"]) == 2
    compare = expand(
        {
            **base,
            "preset": "compare",
            "labels": ["0 h", "1 h", "2 h"],
            "unit": "水位 / cm",
            "series": {"甲池": [2, 5, 8], "乙池": [5, 6, 7], "警戒线": 6},
        }
    )
    node, assets, stats = visual(root, BASE, compare, "compare")
    os.environ["OPENCLASS_NARROW"] = "1"
    retained_views(
        root,
        SimpleNamespace(assets=assets),
        SimpleNamespace(content_json={"content": [node]}),
        {"compare": stats},
    )
    for v in stats["viewports"]:
        assert (
            all(x.get("legend") for x in v["chart_checks"])
            and len(v["chart_checks"]) == 3
        )
    # A percentage scale can start between device pixels. Verify that both
    # endpoints still select their actual labels and readings at both widths.
    rates = expand(
        {
            **base,
            "preset": "compare",
            "labels": [f"{5 * i}%" for i in range(21)],
            "unit": "Humidity (%)",
            "series": {"Control": 54, "Trial": [70 - 2 * i for i in range(21)]},
        }
    )
    node, assets, stats = visual(root, BASE, rates, "edge")
    retained_views(
        root,
        SimpleNamespace(assets=assets),
        SimpleNamespace(content_json={"content": [node]}),
        {"edge": stats},
    )
    assert len(stats["viewports"]) == 2
    for view in stats["viewports"]:
        left, right = view["chart_checks"]
        assert left["tooltip"].startswith("0% ") and "Control 54" in left["tooltip"]
        assert right["tooltip"].startswith("100% ") and "Trial 30" in right["tooltip"]
    for kind in ("mindmap", "flow", "graph"):
        body = (
            {"source": "# Claim\n## Evidence"}
            if kind == "mindmap"
            else (
                {"source": "graph LR\nA-->B"}
                if kind == "flow"
                else {"expressions": ["x^2"], "bounds": [-2, 5, 2, -1]}
            )
        )
        dst = expand({**base, "preset": kind, **body})
        node, assets, stats = visual(root, BASE, dst, "target")
        retained_views(
            root,
            SimpleNamespace(assets=assets),
            SimpleNamespace(content_json={"content": [node]}),
            {"target": stats},
        )
        assert len(stats["viewports"]) >= 1
    for invalid in (
        {"preset": "bar", "name": "X", "labels": ["a", "b"], "values": [-2]},
        {"preset": "pie", "name": "X", "labels": ["a", "b"], "values": [-2, 3]},
        {"preset": "slider", "input": ["x", 0, 1, 0.3, 0], "outputs": [["x", "x"]]},
        {"preset": "quiz", "questions": [["a", ["b", "c"], 0, "b", ["", ""]]]},
    ):
        try:
            expand({**base, **invalid})
        except ValueError:
            continue
        raise AssertionError(invalid)
    print("Compact charts, map, flow, graph and invalid payloads checked.")


if __name__ == "__main__":
    root = runtime()
    if Path(sys.prefix).resolve() != (root / ".venv").resolve():
        py = str(root / ".venv/bin/python")
        os.execv(py, [py, "-B", str(Path(__file__).resolve())])
    sys.path.insert(0, str(root / "apps/api"))
    test(root)
