"""Portable chapter directories and an offline index using student-visible fields only."""

from __future__ import annotations

from html import escape
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import quote

from course import filehash, need

LABELS = {
    "foundation": "基础",
    "method": "方法",
    "practice": "训练",
    "transfer": "迁移",
    "assessment": "验收",
}


def safe(text):
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r'[\x00-\x1f\\/:*?"<>|\x7f]', " ", text)
    text = " ".join(text.split()).strip(" .")
    # Callers prefix every component with its unique, zero-padded ordinal.
    return text.encode("utf-8")[:115].decode("utf-8", "ignore").rstrip(" .")


def paths(task):
    if "design" not in task:
        return f"逐课/{task['order']:03d}-{task['id']}.ridoc", None
    module, title = map(safe, task["path"])
    need(module and title and all(p not in (".", "..") for p in (module, title)), "无效目录")
    return f"逐课/{module}/{title}.ridoc", f"预览/{module}/{title}.html"


def export_one(stage, work, task, report, file):
    report["file"], preview = paths(task)
    if report.get("board_first") and "design" not in task:
        title = safe(task["title"].split(" #")[0])
        prefix = f"{task['order']:03d}-{title}"
        if task.get("chapter"):
            chapter = safe(task["chapter"])
            need(chapter and chapter not in (".", ".."), "章节名无效")
            prefix = chapter + "/" + prefix
        report["file"], preview = f"逐课/{prefix}.ridoc", f"预览/{prefix}.html"
    dst = stage / report["file"]
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file, dst)
    need(filehash(dst) == report["sha256"], "单课复制失败")
    if preview:
        src = work / "checks" / task["id"] / "preview.html"
        dst = stage / preview
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        from course import parse

        need(filehash(dst) == parse(src.parent / "check.json")["preview"], "预览与审阅记录不一致")
        if "design" not in task:
            report.update(preview=preview, chapter=task.get("chapter", "课节"))
            return
        meta = task["design"]
        report.update(
            preview=preview,
            chapter=task["path"][0],
            number=meta["number"],
            kind=meta["kind"],
            goal=task["goal"],
            criteria=meta["check"],
            prerequisites=meta["prerequisites"],
        )


def link(name, path):
    return f'<a href="{quote(path, safe="/")}">{escape(name)}</a>'


def book_index(stage, plan, title, details, packages):
    """Use only explicitly learner-visible chapter names, not private source paths."""
    chapters = []
    for row in plan["lessons"]:
        label = row.get("chapter", "课节")
        if not chapters or chapters[-1]["title"] != label:
            chapters.append({"number": "", "title": label, "lessons": []})
        chapters[-1]["lessons"].append(row["id"])
    return index(stage, dict(plan, chapters=chapters), title, details, packages)


def index(stage, plan, title, details, packages):
    """Use the same total order as the native package, even with gaps and split volumes."""
    included = {r["id"]: r for r in details}
    ids = [k for chapter in plan["chapters"] for k in chapter["lessons"]]
    need(ids == [r["id"] for r in plan["lessons"]], "目录与计划顺序不一致")
    need(
        [k for p in packages for k in p["lessons"]] == [k for k in ids if k in included],
        "分卷和目录顺序不一致",
    )
    rows = {r["id"]: r for r in plan["lessons"]}
    header = plan["lessons"][0].get("design", {})
    blocked = len(plan.get("unresolved", {}))
    missing = len(ids) - len(details)
    warning = f"进度版 · {missing} 节尚未收录，{blocked} 道题待核实" if missing or blocked else ""
    summary = {
        "learner": header.get("learner", ""),
        "target": header.get("target") or plan.get("overview", ""),
        "unresolved_count": blocked,
        "chapters": plan["chapters"],
        "status": "partial" if warning else "complete",
    }
    route = [title, ""]
    if header:
        route += ["适合 " + header["learner"], "学完能做到　" + header["target"]]
    else:
        route.append(plan.get("overview", ""))
    if warning:
        route.append(warning)
    contents = []
    for chapter in plan["chapters"]:
        label = (chapter["number"] + " " + chapter["title"]).strip()
        route += ["", label]
        items = []
        for key in chapter["lessons"]:
            name = rows[key]["title"]
            if key not in included:
                route.append("  " + name + "（待完成）")
                items.append(f"<article><h3>{escape(name)}</h3><p>待完成</p></article>")
                continue
            row = included[key]
            if "kind" not in row:
                text = f"{row['lectures']} 段主讲　{row['followups']} 次追问　{len(row['visuals'])} 个图示及互动"
                route += [name, text, row["file"], row["preview"]]
                items.append(
                    f"<article><div><h3>{escape(name)}</h3><small>{text}</small></div>"
                    f'<div class="actions">{link("打开预览", row["preview"])} {link("单课 RIDOC", row["file"])}</div></article>'
                )
                continue
            kind = LABELS[row["kind"]]
            prereqs = "、".join(row["prerequisites"])
            route += [
                "  " + name + " · " + kind,
                "    目标　" + row["goal"],
                "    自检　" + row["criteria"],
            ]
            if prereqs:
                route.append("    先修　" + prereqs)
            route += ["    " + row["file"], "    " + row["preview"]]
            prev = f"<small>先修　{escape(prereqs)}</small>" if prereqs else ""
            items.append(f"""<article><div><h3>{escape(name)} <span>{kind}</span></h3>
<p>{escape(row["goal"])}</p><p>自检　{escape(row["criteria"])}</p>{prev}</div>
<div class="actions">{link("开始学习", row["preview"])} {link("单课 RIDOC", row["file"])}</div></article>""")
        contents.append(f"<section><h2>{escape(label)}</h2>{''.join(items)}</section>")
    route += ["", "总包"] + ["  " + p["file"] for p in packages]
    route += [
        "",
        "双击学习路线.html 可离线学习。登录 https://open-classes.com/ 后在个人主页「项目」选择「上传 .ridoc」。也可使用本地 Studio。总包与单课任选一种，分卷时按序导入。",
    ]
    pack = "　".join(link(Path(p["file"]).name, p["file"]) for p in packages)
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · 学习路线</title>
<style>*{{box-sizing:border-box}}body{{color:#173230;background:#f5f7f3;margin:0;font:16px/1.65 system-ui,"PingFang SC",sans-serif;overflow-wrap:anywhere}}
main{{margin:auto;max-width:960px;padding:clamp(16px,5vw,50px)}}header{{font-weight:700;color:#006b5b;letter-spacing:.04em}}
h1,h2,h3,p{{margin:0 0 .4em}}h1{{font-size:clamp(26px,5vw,39px);margin-top:.3em}}h2{{font-size:21px}}
section{{margin-top:28px}}article{{background:#fff;border:1px solid #d9e5dd;border-radius:12px;display:flex;justify-content:space-between;align-items:center;gap:18px;padding:18px 22px;margin:10px 0}}
h3{{font-size:18px}}span{{display:inline-block;background:#e1f4ed;color:#075849;font-size:13px;padding:1px 8px;border-radius:7px}}p,small{{color:#415957}}
a{{color:#006650;text-underline-offset:3px}}.actions{{min-width:118px;text-align:center;font-size:14px}}.actions a{{display:block;padding:7px 12px}}.actions a:first-child{{color:white;background:#076b58;border-radius:9px;font-weight:600;text-decoration:none}}a:hover{{text-decoration:underline}}footer{{margin-top:28px;font-size:14px}}strong{{color:#9a421c}}@media(max-width:620px){{article{{display:block;padding:15px}}.actions{{display:flex;flex-wrap:wrap;margin-top:13px}}}}</style>
<main><header>OpenClass　/　学习路线</header><h1>{escape(title)}</h1><p>{escape(header.get("target") or plan.get("overview", ""))}</p>
{("<p>学习起点　" + escape(header["learner"]) + "</p>") if header else ""}<strong>{escape(warning)}</strong>
<p>{len(plan["chapters"])} 个模块　{len(details)} 节可学　{pack}</p>
{"".join(contents)}<footer>可直接打开预览学习。登录 <a href="https://open-classes.com/">OpenClass</a> 后在个人主页「项目」中选择「上传 .ridoc」，或使用本地 Studio。总包和单课任选一种。</footer></main></html>"""
    (stage / "学习路线.html").write_text(html, encoding="utf-8")
    (stage / "课程目录.txt").write_text("\n".join(route) + "\n", encoding="utf-8")
    return summary
