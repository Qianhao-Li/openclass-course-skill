"""Reconcile simple inline notation with the actual Studio renderer."""

import json
import re
import subprocess
from collections import Counter

from course import HERE, need, runtime

# Do not touch fenced code, literal samples, currency, display math or escaped delimiters.
INLINE = re.compile(
    r"(?ms)^`{3}.*?^`{3}[^\n]*|^~~~.*?^~~~[^\n]*|`[^`\n]*`"
    r"|(?<!\\)\$\$.*?(?<!\\)\$\$|\\\[.*?\\\]|\\\(.*?\\\)"
    r"|(?<![\\$])\$([^$\n]+?)(?<!\\)\$(?!\$)"
)


def render(texts):
    proc = subprocess.run(
        ["node", str(HERE / "chat.cjs")],
        input=json.dumps(texts, ensure_ascii=False),
        cwd=runtime(),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    need(proc.returncode == 0, "聊天公式预检失败 " + proc.stderr[-600:])
    return json.loads(proc.stdout)


def repair(entries):
    """Preserve all visible mathematics. Ambiguity stays with the author."""
    selected = [
        (row, field)
        for row, field in entries
        if isinstance(row.get(field), str) and "$" in row[field]
    ]
    if not selected:
        return {}
    original = [row[k] for row, k in selected]
    pending = []
    for pair, text, initial in zip(selected, original, render(original), strict=True):
        missing = {}

        def replace(m):
            inner = m[1]
            # Studio already typesets a grouped numerator over one symbol or a
            # positive integer as a fraction. Accept this spelling only if the
            # source and the re-rendered annotation are exactly that fraction.
            ratio = re.fullmatch(
                r"\(([A-Za-z0-9.+*^\-]{1,120})\)/([1-9]\d*|[a-zA-Z])(=[A-Za-z0-9.+*^\-]{1,120})?",
                inner or "",
            )
            if ratio:
                frac = r"\frac{" + ratio[1] + "}{" + ratio[2] + "}" + (ratio[3] or "")
                if frac in initial["formulas"] and inner not in initial["formulas"]:
                    missing[m[0]] = "$" + frac + "$"
                    return missing[m[0]]
            if (
                not inner
                or m[0] not in initial["plain"]
                or inner.strip() != inner
                or len(inner) > 240
                or "\\" in inner
                or inner.startswith(".")
                or inner.endswith(".")
                or not re.fullmatch(r"[A-Za-z0-9+*/^:,.=(){}_|<>!;\-\\\[\] ]+", inner)
                or not re.search(r"(?:[A-Za-z]|[+*/^=,<>-])", inner)
                or re.search(r"\b[A-Za-z]{3,}\b", inner.replace("\\", " "))
            ):
                return m[0]
            # Invisible TeX fences preserve the formula inside prose. A zero-width
            # group keeps the closing delimiter dot out of sentence punctuation.
            missing[m[0]] = r"$\left." + inner + r"\right.{}$"
            return missing[m[0]]

        proposal = INLINE.sub(replace, text)
        if missing:
            pending.append((pair, proposal, initial, missing))
    changes = {}
    if not pending:
        return changes
    for (pair, proposal, initial, missing), actual in zip(
        pending, render([r[1] for r in pending]), strict=True
    ):
        # Ignore accidental matches in a code sample or already rendered math.
        diff = Counter(actual["formulas"])
        diff.subtract(initial["formulas"])
        wanted = Counter(
            missing[m[0]][1:-1]
            for m in INLINE.finditer(pair[0][pair[1]])
            if m[0] in missing and missing[m[0]].startswith(r"$\left.")
        )
        if diff == wanted and all(m not in actual["plain"] for m in missing):
            pair[0][pair[1]] = proposal
            changes.update(missing)
    return changes
