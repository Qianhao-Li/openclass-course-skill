"""Project private source evidence into the learner-facing citations agreed with the author."""

from __future__ import annotations

import re
from copy import deepcopy

from course import check_text, labels, need, nonempty

KINDS = ("explanation", "example", "question", "answer", "solution", "visual", "supplement")
FIELDS = ("title", "page", "location")
LABELS = {
    "zh": ("讲解出处", "例题出处", "题目出处", "答案出处", "解析出处", "图表出处", "补充资料出处"),
    "en": (
        "Explanation source",
        "Example source",
        "Question source",
        "Answer source",
        "Solution source",
        "Figure source",
        "Supplement source",
    ),
    "fr": (
        "Source du cours",
        "Source de l’exemple",
        "Source de la question",
        "Source de la réponse",
        "Source de la solution",
        "Source de la figure",
        "Source du complément",
    ),
}
CHOOSE = (
    "学生看到的课程要怎样标注出处？可以全部显示、部分显示或完全不显示。"
    "题目和答案、解析的出处可以分开选。这个选择只影响标注，讲解与答案仍按你的要求制作。"
)
SPECIFY = (
    "部分显示时，具体标哪些内容的出处？可以选知识讲解、例题、练习题干、答案、解析、图表或指定章节。"
    "例如只给题干标书名和页码，隐藏答案与解析出处。也可以只标书名或只标某几道题。"
)


def question(policy, sources):
    """Return a question for the author. Reject malformed agent data instead of guessing its meaning."""
    if not policy:
        return CHOOSE
    need(isinstance(policy, dict), "source_display 应为对象")
    mode = policy.get("mode")
    if mode not in ("all", "partial", "none"):
        return CHOOSE
    if mode != "partial":
        need(set(policy) == {"mode"}, "全部显示或不显示时勿保留部分显示的规则")
        return None
    need(set(policy) <= {"mode", "rules"}, "限定显示请使用 rules")
    rules = policy.get("rules")
    if not rules:
        return SPECIFY
    need(isinstance(rules, list), "rules 应为数组")
    for rule in rules:
        need(
            isinstance(rule, dict)
            and set(rule) <= {"kinds", "fields", "sources", "parts", "targets", "lessons"},
            "未知的出处规则，请核对规则名",
        )
        if not rule or any(not value for value in rule.values()):
            return SPECIFY
        for name, values in rule.items():
            selected = labels(values, name)
            domain = {
                "kinds": KINDS,
                "fields": FIELDS,
                "sources": sources,
                "targets": ("board", "chat"),
            }.get(name)
            need(domain is None or selected <= set(domain), "未知的出处范围或字段 " + name)
        if (
            set(rule) <= {"fields", "kinds"}
            and set(rule.get("fields", FIELDS)) == set(FIELDS)
            and set(rule.get("kinds", KINDS)) == set(KINDS)
        ):
            return SPECIFY
    return None


def allowed(policy, task, record, sid, target):
    if policy["mode"] == "all":
        return set(FIELDS)
    selected = set()
    context = {
        "kinds": record["kind"],
        "sources": sid,
        "parts": record.get("part"),
        "targets": target,
        "lessons": task["id"],
    }
    for rule in policy.get("rules", []):
        if all(key not in rule or value in rule[key] for key, value in context.items()):
            selected.update(rule.get("fields", FIELDS))
    return selected


def safe(value):
    check_text(value)
    need(
        len(value) <= 220
        and not re.search(
            r"\n|\r|\[\[visual:|file://|(?:^|[\s(])(?:/|[A-Za-z]:[\\/]|~[/\\])|[\[\]<>$\x60]",
            value,
            re.IGNORECASE,
        ),
        "请使用简短的公开书名或定位，勿填本机路径、控制符或链接标记",
    )
    return value.strip()


def format_ref(record, source, fields, language):
    """Physical pages come only from an explicit, verified subset, never the whole candidate range."""
    pages = record.get("pdf_pages")
    if pages is not None:
        need(
            isinstance(pages, list)
            and pages
            and all(type(n) is int for n in pages)
            and set(pages) <= set(source.get("pages", [])),
            "出处的 PDF 物理页必须在本课已核对的页段内",
        )
    if not fields:
        return None
    name = safe(record["title"]) if "title" in fields else ""
    loc = []
    if "page" not in fields:
        for value in [name, record.get("location", "") if "location" in fields else ""]:
            need(
                not re.search(r"第\s*\d+\s*页|\b(?:pp?\.|pages?\s+)\s*\d+", value, re.IGNORECASE),
                "书名或章节夹带了未选择的页码，页码请单独填入 page",
            )
    if "page" in fields:
        if record.get("page") is not None:
            need(type(record["page"]) in (int, str), "印刷页码应为数字或页码字符串")
            page = safe(str(record["page"]))
            need(
                re.fullmatch(
                    r"[A-Za-z0-9一二三四五六七八九十百千零〇]+(?:[、,，–—-][A-Za-z0-9一二三四五六七八九十百千零〇]+)*",
                    page,
                ),
                "page 仅写已核实的印刷页码。其他定位用 location",
            )
            loc.append(f"第 {page} 页" if language == "zh" else f"p. {page}")
        elif pages:
            nums = ", ".join(map(str, pages))
            loc.append(f"PDF 第 {nums} 页" if language == "zh" else f"PDF p. {nums}")
    if "location" in fields and record.get("location"):
        loc.append(safe(record["location"]))
    if fields == set(FIELDS):
        need(loc, "完整出处要有核实的页码或章节、题号等定位，不得猜页码")
    need(name or loc, "此处缺少用户选择的标注字段，请补核或记录无法定位的原因")
    # Only filtered values can enter the course or its event metadata.
    public = {}
    if name:
        public["title"] = name
    if loc:
        public["location"] = " · ".join(loc)
    label = LABELS[language][KINDS.index(record["kind"])]
    if language == "zh" and name and not name.startswith("《"):
        name = "《" + name + "》"
    return " · ".join(v for v in [label, name, *loc] if v), public


# Catch pasted citation lines in drafts from earlier batches. More subtle references,
# image pixels and interactive content still need the agent's review.
INLINE_CREDIT = re.compile(
    r"(?im)(?:^\s*(?:>\s*)?(?:\*{1,2})?(?:题干|题目|例题|答案|解析|讲解|图表|资料|参考)?(?:出处|来源|参考资料|source|reference)\s*(?:[:：·]|《)|(?:出自|选自|引自|摘自)\s*《|《[^》\n]+》\s*[，,·]?\s*(?:PDF\s*)?第\s*\d+\s*页)"
)


def review_text(*values):
    for text in values:
        if isinstance(text, str):
            need(
                not INLINE_CREDIT.search(text),
                "发现直接写在成品中的出处，请改用 citations 并核对显示范围",
            )


def render(task, draft):
    """Return a fresh copy so changing a decision never edits the author's source notes."""
    policy = task["source_display"]
    result = deepcopy(draft)
    if policy["mode"] != "all":
        review_text(task["title"], draft["summary"])
        for section in draft["sections"]:
            review_text(section["title"], section["body"])
            for turn in section["turns"]:
                review_text(turn["ask"], turn["answer"])
        review_text(draft["closing"]["ask"], draft["closing"]["answer"])
        for image in draft.get("visuals", {}).values():
            review_text(image.get("title"), image.get("caption"), image.get("description"))
    language = result.get("citation_language", "zh")
    need(language in LABELS, "citation_language 支持 zh、en、fr")
    traced = set()
    board_refs = []

    def annotate(block, target):
        lines, refs = [], []
        for record in block.pop("citations", []):
            need(
                isinstance(record, dict)
                and set(record)
                <= {"ref", "kind", "part", "title", "page", "pdf_pages", "location"},
                "请核对 citations 字段",
            )
            index = record.get("ref")
            need(
                type(index) is int and 1 <= index <= len(task["sources"]),
                "出处须引用本课 sources 中从 1 起的序号",
            )
            need(record.get("kind") in KINDS, "标明出处属于讲解、题干、答案或其他具体部分")
            src = task["sources"][index - 1]
            traced.add(index)
            fields = allowed(policy, task, record, src["id"], target)
            item = format_ref(record, src, fields, language)
            if item:
                line, meta = item
                if line not in lines:
                    lines.append(line)
                if meta not in refs:
                    refs.append(meta)
        if lines:
            block["body" if target == "board" else "answer"] += "\n\n" + "\n\n".join(lines)
        if target == "board":
            board_refs.extend(r for r in refs if r not in board_refs)
        else:
            block["_references"] = refs

    for section in result["sections"]:
        annotate(section, "board")
        for turn in section["turns"]:
            annotate(turn, "chat")
    annotate(result["closing"], "chat")
    result["_references"] = board_refs
    if policy["mode"] != "none":
        missing = set(range(1, len(task["sources"]) + 1)) - traced
        for index in sorted(missing):
            need(
                nonempty(draft.get("citation_exceptions", {}).get(str(index))),
                f"来源 {index} 未对应到任何内容。请补 citations 或在工作稿说明未使用或定位不足的原因",
            )
    return result
