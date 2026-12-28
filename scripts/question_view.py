"""A separate attempt view for authors and reviewers. Does not alter the course."""
import re

_NUMBERED = re.compile(r"^(?:第\s*\d+\s*题|(?:Question|Problem|Exercise|Exercice|Problème)\s*\d+\b)",re.I)
_LABEL = re.compile(r"^\s*(?:#{1,6}\s+|\*\*|__)(题目|题干|题面|问题|Problem|Question|Énoncé|关键步骤|解答|解题要点|解法|提示|答案|Solution|Key steps|Hint|Réponse|Indication)(?=\s|[:：*_]|$)(?:[:：]?\*\*|__)?\s*[:：]?\s*(.*)$", re.I)
_START = {"题目","题干","题面","问题","problem","question","énoncé"}


def question_view(units):
    items, review = [], []
    for index, item in enumerate(units, 1):
        number = item.get("unit", index)
        current = None
        seen = False
        fence = ""
        for line in item["body"].splitlines() + ["**解答**"]:
            code = re.match(r"^\s*(`{3,}|~{3,})", line)
            if code and (not fence or code[1].startswith(fence)):
                fence = "" if fence else code[1]
            marker = None if fence or code else _LABEL.fullmatch(line)
            if marker:
                if current is not None:
                    text = "\n".join(current).strip()
                    if text:
                        items.append({"unit": number, "statement": text})
                    elif number not in review:
                        review.append(number)
                starts = marker[1].casefold() in _START
                current = [marker[2]] if starts else None
                seen |= starts
            elif current is not None:
                current.append(line)
        if not seen and _NUMBERED.match(item.get("title","").strip()):
            review.append(number)
    return {"statements": items, "check_units": review}


def inspect_guide(guide):
    from course import parse, save
    guide_data = parse(guide)
    result = question_view(guide_data["units"])
    if not result["statements"] and not result["check_units"]:
        return {}
    file = guide.with_suffix(".problems.json")
    save(file, {"board_sha256":guide_data["board_sha256"], **result})
    return {"attempt_view": str(file), "problems": len(result["statements"]), "check_units": result["check_units"]}
