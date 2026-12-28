"""Exercise the published examples with Studio's offline SVG viewer, without a course."""

import json
import os
import re
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]


def exercise(root):
    from native import retained_views, visual

    def render(data, narrow=False):
        os.environ["OPENCLASS_NARROW"] = "1" if narrow else "0"
        node, blobs, stats = visual(root, BASE, data, "example")
        # Author-only checks must not change the retained artifact.
        bare = {k: v for k, v in data.items() if k not in ("visible_labels", "chart_checks")}
        assert node == visual(root, BASE, bare, "example")[0]
        archive = SimpleNamespace(assets=blobs)
        board = SimpleNamespace(content_json={"content": [node]})
        retained_views(root, archive, board, {"example": stats})
        views = stats["viewports"]
        assert [v["width"] for v in views] == ([740, 360] if narrow else [740])
        assert all(v["graphics"] and not v["overflow"] for v in views)
        return views

    def reject(data, message):
        try:
            render(data)
        except ValueError as exc:
            assert "chart_checks" in str(exc) and message in str(exc), str(exc)
        else:
            raise AssertionError(f"Should have rejected {message}")

    def toggled(check, counts):
        states = check["legend"]["states"]
        assert [s["marks"] for s in states] == counts
        assert [s["present"] for s in states] == [True, False, True]

    text = (BASE / "references/charts.md").read_text(encoding="utf-8")
    line, pie = map(json.loads, re.findall(r"```json\n(.*?)\n```", text, re.DOTALL))
    for view in render(line, narrow=True):
        first, second = view["chart_checks"]
        assert first["tooltip"] == "1 h 甲池 5 乙池 6"
        assert second["tooltip"] == "2 h 甲池 8 乙池 7" and "legend" not in second
        toggled(first, [6, 3, 6])
    for view in render(pie, narrow=True):
        (check,) = view["chart_checks"]
        assert check["tooltip"] == "方片 3 枚 · 可见部分的 30%"
        assert check["legend"]["hidden_tooltip"] == "方片 3 枚 · 可见部分的 60%"
        toggled(check, [3, 2, 3])

    # An ordinary pie legend may also hide the very item just inspected.
    other = deepcopy(pie)
    other["chart_checks"][0].pop("hidden_expect")
    other["chart_checks"][0]["legend"] = "方片"
    toggled(render(other)[0]["chart_checks"][0], [3, 2, 3])
    bar = deepcopy(line)
    bar["chart_checks"].pop()
    bar["payload"]["xAxis"]["boundaryGap"] = True
    for series in bar["payload"]["series"]:
        series["type"] = "bar"
    toggled(render(bar)[0]["chart_checks"][0], [6, 3, 6])
    scatter = deepcopy(line)
    scatter["visible_labels"] = ["乙池"]
    scatter["chart_checks"] = [
        {"series": "乙池", "index": 1, "expect": ["乙池 (1,6)"], "legend": "乙池"}
    ]
    scatter["payload"]["xAxis"] = {"type": "value", "min": 0, "max": 3}
    scatter["payload"]["tooltip"] = {"trigger": "item", "confine": True, "formatter": "{a} ({c})"}
    for series in scatter["payload"]["series"]:
        series.update(type="scatter", data=[[i, v] for i, v in enumerate(series["data"])])
    toggled(render(scatter)[0]["chart_checks"][0], [6, 3, 6])

    static = deepcopy(line)
    del static["chart_checks"], static["payload"]["tooltip"]
    assert "chart_checks" not in render(static)[0]
    for invalid in ([], None, True):
        reject(dict(line, chart_checks=invalid), "chart_checks")
    reject(dict(line, image="unused"), "chart_checks")
    reject(dict(line, engine="parameter"), "chart_checks")
    target = line["chart_checks"][0]
    reject(dict(line, chart_checks=[dict(target, index=9)]), "无法唯一定位")
    reject(dict(line, chart_checks=[dict(target, expect=["6"])]), "缺少「6」")
    wrong = deepcopy(line)
    wrong["payload"]["series"][0]["data"][1] = 15
    wrong["payload"]["yAxis"]["max"] = 20
    wrong["chart_checks"][0]["expect"] = ["5"]
    reject(wrong, "缺少「5」")
    wrong = deepcopy(pie)
    wrong["chart_checks"][0]["hidden_expect"] = ["30%"]
    reject(wrong, "缺少「30%」")
    wrong = deepcopy(line)
    wrong["payload"]["legend"]["selectedMode"] = False
    reject(wrong, "目标读数或图形仍在")
    wrong = deepcopy(line)
    wrong["payload"]["tooltip"]["show"] = False
    reject(wrong, "悬浮后没有显示提示")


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
    print("Offline chart interactions passed.")
