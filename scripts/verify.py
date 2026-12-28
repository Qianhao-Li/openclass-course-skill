"""Small exact checks for quantities, cases, finite populations and polynomial claims.
The input language is data. No evaluation of user code or symbolic-string imports.
"""

import ast
import re
from fractions import Fraction as Q

from course import fingerprint, need, nonempty, parse
from teaching import normalized

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,23}")
LITERAL = re.compile(r"[+-]?(?:\d+(?:\.\d+)?|\d+/[1-9]\d*)")


def rational(v):
    s = str(v)
    need(len(s) <= 64 and LITERAL.fullmatch(s), "用整数、十进制小数或分数填写数值")
    return Q(s)


def trim(seq):
    a = list(seq)
    while len(a) > 1 and not a[-1]:
        a.pop()
    need(len(a) <= 65, "多项式次数上限为 64")
    need(
        all(max(c.numerator.bit_length(), c.denominator.bit_length()) <= 4096 for c in a),
        "数值超出自动验算范围",
    )
    return tuple(a)


def product(a, b):
    need(len(a) + len(b) <= 66, "多项式次数上限为 64")
    c = [Q(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            c[i + j] += x * y
    return trim(c)


class Formula:
    def __init__(self, text, names, poly=False):
        need(nonempty(text) and len(text) <= 450, "表达式须为 1 至 450 个字符")
        self.text = text.strip().replace("^", "**")
        self.poly = poly
        try:
            tree = ast.parse(self.text, mode="eval")
        except (SyntaxError, ValueError, RecursionError) as e:
            raise ValueError("请核对表达式") from e
        nodes = list(ast.walk(tree))
        need(len(nodes) <= 130 and "#" not in text, "表达式过长或含注释")
        allowed = (
            ast.Expression,
            ast.Constant,
            ast.Name,
            ast.Load,
            ast.BinOp,
            ast.UnaryOp,
            ast.Add,
            ast.Sub,
            ast.Mult,
            ast.Div,
            ast.Pow,
            ast.UAdd,
            ast.USub,
        )
        if not poly:
            allowed += (
                ast.Compare,
                ast.Lt,
                ast.Gt,
                ast.LtE,
                ast.GtE,
                ast.Eq,
                ast.NotEq,
                ast.BoolOp,
                ast.And,
                ast.Or,
                ast.Not,
            )
        for node in nodes:
            need(isinstance(node, allowed), "仅支持四则、非负整次幂与数值条件")
            if isinstance(node, ast.Name):
                need(node.id in names, "未声明变量 " + node.id)
            if isinstance(node, ast.Constant):
                rational(ast.get_source_segment(self.text, node))
            if isinstance(node, ast.Pow):
                continue
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
                need(
                    isinstance(node.right, ast.Constant)
                    and type(node.right.value) is int
                    and 0 <= node.right.value <= 32,
                    "指数只支持 0 至 32 的整数字面量",
                )
        self.root = tree.body

    def run(self, values):
        def numeric(n):
            value = calc(n)
            need(isinstance(value, tuple), "逻辑值不能充当数值")
            return value

        def boolean(n):
            result = calc(n)
            need(type(result) is bool, "条件的结果必须是逻辑值")
            return result

        def calc(n):
            if isinstance(n, ast.Constant):
                return (rational(ast.get_source_segment(self.text, n)),)
            if isinstance(n, ast.Name):
                return values[n.id]
            op = getattr(n, "op", None)
            if isinstance(n, ast.UnaryOp):
                if isinstance(op, ast.Not):
                    return not boolean(n.operand)
                a = numeric(n.operand)
                return tuple(-x for x in a) if isinstance(op, ast.USub) else a
            if isinstance(n, ast.BoolOp):
                return (all if isinstance(op, ast.And) else any)(boolean(t) for t in n.values)
            if isinstance(n, ast.Compare):
                x = numeric(n.left)[0]
                for oper, node in zip(n.ops, n.comparators):
                    y = numeric(node)[0]
                    if not {
                        ast.Eq: x == y,
                        ast.NotEq: x != y,
                        ast.Gt: x > y,
                        ast.GtE: x >= y,
                        ast.Lt: x < y,
                        ast.LtE: x <= y,
                    }[type(oper)]:
                        return False
                    x = y
                return True
            a = numeric(n.left)
            if isinstance(op, ast.Pow):
                k = n.right.value
                need(k or a != (Q(0),) or self.poly, "不自动判定 0 的零次幂")
                out = (Q(1),)
                for _ in range(k):
                    out = product(out, a)
                return out
            b = numeric(n.right)
            if isinstance(op, ast.Mult):
                return product(a, b)
            if isinstance(op, ast.Div):
                if self.poly:
                    need(
                        len(b) == 1
                        and b[0]
                        and not any(isinstance(t, ast.Name) for t in ast.walk(n.right)),
                        "符号验算仅允许常数非零分母，其他情形需另证定义域",
                    )
                return trim(x / b[0] for x in a)
            sign = 1 if isinstance(op, ast.Add) else -1
            return trim(
                (a[i] if i < len(a) else Q(0)) + sign * (b[i] if i < len(b) else Q(0))
                for i in range(max(len(a), len(b)))
            )

        value = calc(self.root)
        return value if self.poly or isinstance(value, bool) else value[0]


def calculate(row):
    kind = row.get("kind", "cases")
    if kind in ("derivative", "identity"):
        var = row.get("var", "x")
        need(isinstance(var, str) and NAME.fullmatch(var), "核对多项式变量")

        def coeff(s):
            return Formula(s, [var], True).run({var: (Q(0), Q(1))})

        lhs = coeff(row["expr"])
        if kind == "derivative":
            lhs = trim([i * v for i, v in enumerate(lhs) if i] or [Q(0)])
        need(
            lhs == coeff(row["expect"]),
            "多项式系数不一致，实算低次至高次 " + str(list(map(str, lhs))),
        )
        return {"kind": kind, "coefficients": list(map(str, lhs))}
    need(kind in ("cases", "count", "sum"), "未知验算类型")
    names = row.get("vars", [])
    need(
        isinstance(names, list)
        and len(names) <= 12
        and all(isinstance(n, str) and NAME.fullmatch(n) for n in names)
        and len(names) == len(set(names)),
        "检查变量名和次序",
    )
    expr = Formula(row["expr"], names)
    rows = row.get("rows", [])
    need(isinstance(rows, list) and 1 <= len(rows) <= 2048, "每个验算项提供 1 至 2048 行")
    total = Q(0)
    for i, values in enumerate(rows, 1):
        need(
            isinstance(values, list) and len(values) == len(names) + (kind == "cases"),
            f"第 {i} 行列数错误",
        )
        try:
            actual = expr.run({k: (rational(v),) for k, v in zip(names, values)})
        except ZeroDivisionError as e:
            if kind == "cases" and values[-1] is None:
                continue
            raise ValueError(f"第 {i} 行遇到零分母") from e
        if kind == "cases":
            y = values[-1]
            valid = actual is y if type(actual) is bool else y is not None and rational(y) == actual
            need(valid, f"第 {i} 行代入 {values[:-1]} 得 {actual}，与声明的 {y} 不一致")
        elif kind == "count":
            need(type(actual) is bool, "计数须提供布尔判据")
            total += int(actual)
        else:
            need(isinstance(actual, Q), "求和须提供数值")
            total += actual
    result = {"kind": kind, "rows": len(rows)}
    if kind != "cases":
        need(rational(row["expect"]) == total, f"实算{total}，核对汇总值")
        result["result"] = str(total)
    return result


def run(items, sections):
    need(isinstance(items, list) and 1 <= len(items) <= 96, "请提交 1 到 96 个验算条目")
    out = []
    for i, row in enumerate(items, 1):
        try:
            u = row.get("unit")
            need(type(u) is int and 1 <= u <= len(sections), "验算段号不在范围内")
            unit = sections[u - 1]
            text = unit["body"]
            if "turns" in unit:
                text += "\n" + "\n".join(t["answer"] for t in unit["turns"])
            else:
                text += "\n" + "\n".join(t["text"] for t in unit.get("lectures", []))
            quote = row.get("quote")
            need(
                nonempty(quote) and normalized(quote) in normalized(text), "请摘录当前段的实际原句"
            )
            out.append({"unit": u, "quote": quote, "expr": row["expr"], **calculate(row)})
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as e:
            raise ValueError(f"自动验算第 {i} 项未通过，{e}") from e
    return {"schema": 1, "source": fingerprint(items), "results": out}


def check(work, task, sections):
    f = work / "verification" / (task["id"] + ".json")
    return run(parse(f), sections) if f.exists() else None
