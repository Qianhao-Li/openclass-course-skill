"""Compile board-ordered teaching into ordinary, complete RIDOC exchanges."""

from __future__ import annotations

import re
import unicodedata
from copy import deepcopy

from course import check_text, need, nonempty

STYLE = "lecture_first"
DIALOGUE_VERSION = "requests-v2"
REQUESTS = {
    "zh": ("开始讲第一节", "继续讲下一节", "请总结这节课"),
    "en": (
        "Start the first section.",
        "Continue to the next section.",
        "Please summarize this lesson.",
    ),
    "fr": ("Commence la première section.", "Passe à la section suivante.", "Résume cette leçon."),
}
SOURCES = {
    "explain": "external_authored_lecture",
    "followup": "external_authored_followup",
    "summary": "external_authored_summary",
}
LABELS = {
    "zh": ("逐项讲解与追问", "预设追问", "本课小结"),
    "en": ("Walkthrough and questions", "Student follow-up", "Lesson recap"),
    "fr": ("Explications et questions", "Question d’élève", "Bilan du cours"),
}


def language(draft):
    return draft.get("teaching_language", draft.get("citation_language", "zh"))


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()


def key(text):
    return "".join(c for c in normalized(text) if c.isalnum())


def learning_request(block, label, title, fixed=None):
    text = block.get("request")
    hint = f" 请将 request 写为“{fixed}”" if fixed else " 请填写用户开始、继续或总结的学习请求 request"
    need(nonempty(text), label + hint)
    check_text(text)
    need("[[visual:" not in text, label + " 对话中不可插入图位")
    text = text.strip()
    need(
        key(text)
        and key(text) not in {key(title), key(block["text"])}
        and not re.match(r"^\d+(?:\.\d+)*\s*[·•]\s*", text),
        label + (hint if fixed else " 请写自然的学习请求，不能用编号和标题或照抄回答"),
    )
    return fixed if fixed is not None else text


def statement(block, label, dialogue=False):
    allowed = {"text", "items", "citations"}
    if dialogue:
        allowed.add("request")
        if label != "小结":
            allowed.add("start_at")
    need(
        isinstance(block, dict) and set(block) <= allowed,
        label + " 请核对主讲字段，疑难追问另写",
    )
    text = block.get("text")
    check_text(text)
    # In guided dialogues a quoted question may itself be the object of study.
    # Preserve the legacy contract. For paired messages the reviewer sees the
    # opening in context; the sequence checks still require the explanation first.
    if not dialogue:
        need(not question_opening(text), label + " 开头先给出解释，再提出问题")
    return text.strip()


def question_opening(text):
    first = re.sub(r"\x60[^\x60]+\x60|\$[^$]+\$|https?://\S+", "", text).strip()
    first = re.split(r"[。！!\n]|\.(?=\s|$)", first, maxsplit=1)[0].strip()
    return bool(re.search(r"[?？]", first))


def compile_draft(draft, task):
    """Keep old saved drafts readable. All new batches require the lecture-first format."""
    result = deepcopy(draft)
    sections = result["sections"]
    structured = (
        draft.get("_board_first")
        or task.get("teaching_style") == STYLE
        or any("lecture" in s for s in sections)
    )
    result["_lecture_first"] = structured
    if not structured:
        return result
    lang = language(result)
    need(lang in LABELS, "teaching_language 支持 zh、en、fr")
    result.setdefault("citation_language", lang)
    dialogue = result.get("_dialogue", False)
    prompts = REQUESTS[lang] if dialogue == DIALOGUE_VERSION else None
    reserved = {key(s) for values in REQUESTS.values() for s in values} if prompts else set()
    questions = set()
    for index, section in enumerate(sections, 1):
        label = f"{task['id']} §{index}"
        if draft.get("_board_first"):
            leads = section.pop("lectures")
        else:
            need("turns" not in section and "lecture" in section, label + " 先写主讲")
            leads = [section.pop("lecture")]
        need(leads, label + " 缺少主讲")
        turns = []
        for part, lead in enumerate(leads, 1):
            text = statement(lead, label, dialogue)
            need(key(text) != key(section["title"]), label + " 请讲清标题中的内容")
            need(
                all(normalized(text) != normalized(t["answer"]) for t in turns), label + " 主讲重复"
            )
            if "start_at" in lead:
                need(part > 1 and nonempty(lead["start_at"]), label + " 仅续讲可指定起始小标题")
            cue = f"{index:02d}" + (f".{part}" if len(leads) > 1 else "")
            turns.append(
                {
                    "kind": "explain",
                    "ask": (
                        learning_request(
                            lead,
                            label,
                            section["title"],
                            prompts[0 if index == 1 and part == 1 else 1] if prompts else None,
                        )
                        if dialogue
                        else f"{cue} · {section['title']}"
                    ),
                    **({"start_at": lead["start_at"]} if "start_at" in lead else {}),
                    "answer": text,
                    "items": lead.get("items", []),
                    "citations": lead.get("citations", []),
                }
            )
        followups = section.get("followups", [])
        need(isinstance(followups, list), label + " followups 应为数组")
        for j, follow in enumerate(followups, 1):
            where = f"{label} 追问 {j}"
            need(
                isinstance(follow, dict)
                and set(follow) <= {"ask", "answer", "basis", "items", "citations", "value"},
                where + " 请核对追问字段",
            )
            ask, answer, basis = follow.get("ask"), follow.get("answer"), follow.get("basis")
            check_text(ask)
            check_text(answer)
            need(
                nonempty(basis)
                and key(basis)
                and any(normalized(basis) in normalized(t["answer"]) for t in turns),
                where + " 的 basis 须摘自本项已经讲过的原句或片段",
            )
            question = key(ask)
            if dialogue:
                need(
                    question not in reserved
                    and question not in {key(t["ask"]) for t in turns}
                    and not re.fullmatch(
                        r"(?:请)?(?:继续(?:讲解|讲)?(?:下一(?:节|小节|项|题|步))?|下一(?:节|小节|项|题|步))"
                        r"|(?:please)?(?:continue|next(?:section|step)?)|(?:continuez|suivant)",
                        question,
                    ),
                    where + " 推进请求属于主讲，不计作追问",
                )
            need(
                question and question not in questions and question != key(section["title"]),
                where + " 追问重复或仅复述标题",
            )
            need(
                question != key(answer)
                and all(normalized(answer) != normalized(t["answer"]) for t in turns),
                where + " 回答需推进理解，不能重复问题或照抄前文",
            )
            if draft.get("_board_first"):
                need(all(question != key(t["answer"]) for t in turns), where + " 重复主讲")
                result.setdefault("_question_review", []).append(
                    {"unit": index, "ask": ask, "basis": basis, "value": follow["value"]}
                )
            # A follow-up points back to the exact answer it builds on, even
            # when a later part of this same case was taught in between.
            linked = {}
            if dialogue and any("start_at" in t for t in turns):
                linked["based_on"] = next(
                    i
                    for i in reversed(range(len(turns)))
                    if normalized(basis) in normalized(turns[i]["answer"])
                )
            questions.add(question)
            turns.append(
                {
                    "kind": "followup",
                    **linked,
                    "ask": ask.strip(),
                    "answer": answer.strip(),
                    "items": follow.get("items", []),
                    "citations": follow.get("citations", []),
                }
            )
        section["turns"] = turns
        section.pop("followups", None)
    closing = result["closing"]
    summary = statement(closing, "小结", dialogue)
    result["closing"] = {
        "ask": (
            learning_request(closing, "小结", LABELS[lang][2], prompts[2] if prompts else None)
            if dialogue
            else LABELS[lang][2]
        ),
        "answer": summary,
        "citations": closing.get("citations", []),
    }
    return result


def source(draft, turn):
    # The viewer renders *_lecture and *_summary as headings. The generic
    # authored source preserves both bubbles while metadata stores turn intent.
    if draft.get("_dialogue") or not draft.get("_lecture_first"):
        return "external_authored"
    return SOURCES[turn["kind"]]
