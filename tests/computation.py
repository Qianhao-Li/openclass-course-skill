"""Exact arithmetic, conditional/domain checks, explicit finite sets and safe failure."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify import calculate, run


def rejects(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


def test():
    assert calculate(dict(expr="p+q", vars=["p", "q"], rows=[["0.1", "1/5", "3/10"]]))["rows"] == 1
    assert calculate(dict(kind="identity", expr="(x-3)^2", expect="x^2-6*x+9"))["coefficients"] == [
        "9",
        "-6",
        "1",
    ]
    derivative = dict(kind="derivative", expr="(x^3-3*x)/2", expect="3*(x^2-1)/2")
    assert calculate(derivative)["coefficients"] == ["-3/2", "0", "3/2"]
    assert (
        calculate(dict(kind="sum", expr="n*m", vars=["n", "m"], rows=[[4, 2], [3, 5]], expect=23))[
            "result"
        ]
        == "23"
    )
    assert (
        calculate(
            dict(
                kind="count",
                vars=["t"],
                expr="t==0 or 0<1/t<1",
                rows=[[-1], [0], [1], [2]],
                expect=2,
            )
        )["result"]
        == "2"
    )
    assert calculate(dict(expr="1/(x-2)", vars=["x"], rows=[[2, None], ["3/2", -2]]))
    for b in [
        dict(derivative, expect="3*x^2/2"),
        dict(derivative, expr="x/x", expect="0"),
        dict(derivative, expr="x^32^32"),
        dict(derivative, expr="1/0"),
        dict(expr="1/0", rows=[[0]]),
        dict(expr="x", vars=["x"], rows=[[1, True]]),
        dict(expr="x>0", vars=["x"], rows=[[0, True]]),
        dict(expr="32+24", rows=[[52]]),
        dict(expr="y", rows=[[2]]),
        dict(expr="1e9000", rows=[[0]]),
        dict(expr="__import__('sys')", rows=[[0]]),
        dict(expr="(1).__class__", rows=[[0]]),
    ]:
        rejects(calculate, b)
    rows = [dict(unit=1, quote="slope", **derivative)]
    assert run(rows, [dict(body="Check the slope")])
    rejects(run, rows, [dict(body="New paragraph")])
    print(
        "Checked exact functions, tables, boundary points, missing evidence and malicious syntax."
    )


if __name__ == "__main__":
    test()
