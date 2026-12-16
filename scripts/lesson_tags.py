"""Learner-visible topic labels. Keep lesson metadata and the title suffix identical."""

import re
import unicodedata

from course import need, nonempty

# Only a standalone # introduces a label. Keep math, URL fragments, and C# intact.
TOKEN = re.compile(
    r"(?<!\S)[#＃](?:\[([^\[\]\r\n]+)\]|([^\s,，、;；#＃\[\]]+[#＃]?))(?=$|\s|[,，、;；])"
)
PLAIN = re.compile(r"^[\w.+\-]+#?$", re.UNICODE)


def normalize(values):
    need(isinstance(values, list), "请按课节提供 tags 数组")
    result = {}
    for raw in values:
        need(nonempty(raw), "标签不能为空")
        label = " ".join(unicodedata.normalize("NFKC", raw).strip().lstrip("#").split())
        need(
            1 <= len(label) <= 40
            and not re.search(r"[\[\],，、;；<>\\/\x00-\x1f]", label)
            and any(c.isalnum() for c in label),
            "标签应为 1–40 个字符的简短主题",
        )
        result.setdefault(label.lower(), label)
    return list(result.values())


def tag_lesson(row, tags=None):
    title = row["title"]
    inline = [a or b for a, b in TOKEN.findall(title)]
    base = TOKEN.sub("", title).strip() if inline else title.strip()
    need(tags is None or isinstance(tags, list), "请按课节提供 tags 数组")
    values = normalize((tags or []) + inline)
    if not values:
        # A fallback for legacy layouts. The author reviews terms, specificity and spelling.
        text = re.sub(r"^\d+(?:\.\d+)*\s+", "", base)
        pieces = re.split(r"[，。·、,:：！!？?；;|／/（）()—]", text)
        for part in sorted(pieces, key=lambda p: len(p.strip()) < 2):
            term = re.sub(r"[\[\]#＃$\\<>]", "", part).strip()[:40]
            if any(c.isalpha() for c in term):
                values = normalize([term])
                break
    need(values and base, "请为本课提供与主讲内容对应的 tags 和课名")
    row["tags"] = values
    suffix = " ".join("#" + (v if PLAIN.fullmatch(v) else "[" + v + "]") for v in values)
    row["title"] = base + " " + suffix
    return row
