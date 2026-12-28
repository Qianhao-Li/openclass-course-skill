"""Use the pinned OpenClass message renderer. No paid calls."""

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from inline import render, repair


def check():
    math = ["0,-1,-3,7", "-3t", "+3t", "a,b", "0.40a", "2f(4)", "(3,f(3))"]
    before = ["此处读作 $" + m + "$。" for m in math]
    untouched = [
        "$x^2$",
        "`$a,b$`",
        r"\$5 and \$7",
        "pay $5 on $2",
        "$$x+1$$",
        "~~~\n$a,b$\n~~~",
        r"\(0.40a\)",
        "a $5 to $10 range",
        "The shell uses $HOME and $PATH",
    ]
    samples = [{"text": s} for s in [*before, *untouched]]
    # The current public renderer already parses all seven. Keep authored
    # notation verbatim, and exercise the fallback for older custom renderers.
    assert not repair([(v, "text") for v in samples])
    assert [v["text"] for v in samples] == before + untouched
    for target, record in zip(math, render(before), strict=True):
        assert record["formulas"] == [target] and "$" not in record["plain"], record
    for fence in ["~~~", "```", "```text"]:
        source = fence + "\n$a,b$\n" + fence[:3] + "\n\nNow $x^2$."
        item = render([source])[0]
        assert item["formulas"] == ["x^2"] and "$a,b$" in item["html"] and "<pre" in item["html"]
    def legacy(texts):
        return [{"plain": t, "formulas": []} if t in before else r
                for t, r in zip(texts, render(texts), strict=True)]
    with patch("inline.render", legacy):
        changes = repair([(v, "text") for v in samples])
    assert len(changes) == len(math), changes
    assert [v["text"] for v in samples[len(math) :]] == untouched
    current = render([v["text"] for v in samples[: len(math)]])
    for target, record in zip(math, current, strict=True):
        assert record["formulas"] == [r"\left." + target + r"\right.{}"], record
        assert "$" not in record["plain"]
    assert not repair([(v, "text") for v in samples])
    entry = {"text": "验证 $(15-27)/4=-3$，再算 $2f(4)$。"}
    rendered = render([entry["text"]])[0]
    repaired = repair([(entry, "text")])
    assert repaired["$(15-27)/4=-3$"] == r"$\frac{15-27}{4}=-3$"
    assert render([entry["text"]])[0]["formulas"][:1] == rendered["formulas"][:1]
    variable = {"text": "在零点以外代入 $(h^3-3h)/h=h^2-3$。"}
    repair([(variable, "text")])
    assert r"$\frac{h^3-3h}{h}=h^2-3$" in variable["text"]
    print(
        "Seven native formula types and legacy repairs verified. Code, prose, currency and working math preserved."
    )


if __name__ == "__main__":
    check()
