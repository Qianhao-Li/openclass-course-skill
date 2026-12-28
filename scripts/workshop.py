"""Private, per-lesson preparation and a separate second read of the draft board.

The author supplies the pedagogy. These checks establish scope, actual excerpts
and version identity. Independent review still has to judge the explanations.
"""

from __future__ import annotations

from course import MARK, fingerprint, labels, need, nonempty, parse, save
from teaching import normalized

VERSION = "prepare-deepen-v1"
LENSES = ("first_read", "revision_use", "transfer")


def folder(work, task):
    return work / "authoring" / task["id"]


def active(work, task):
    return (
        task.get("board_workflow") == VERSION or (folder(work, task) / "preparation.json").is_file()
    )


def require_text(obj, fields, where):
    need(isinstance(obj, dict), f"{where} 须为对象")
    for name in fields:
        need(nonempty(obj.get(name)), f"{where} 缺少 {name}")


def prepare(work, task):
    """Create a worksheet once. Never overwrite an author's working notes."""
    path = folder(work, task) / "preparation.json"
    if not path.exists():
        save(
            path,
            {
                "task_sha256": task["task_sha256"],
                "learner": "",
                "outcome": "",
                "route": [{"items": task["items"], "basis": "", "teach": ""}],
                "difficulty": "",
                "transfer": {"challenge": "", "criterion": ""},
                "presentation": "",
                "visuals": {},
            },
        )
        stage = "prepare"
    else:
        preparation(work, task)
        stage = "write_board"
    return {
        "lesson": task["id"],
        "status": stage,
        "worksheet": str(path),
        "instructions": "references/workshop.md",
    }


def preparation(work, task):
    path = folder(work, task) / "preparation.json"
    need(path.is_file(), f"请先运行 prepare 并完成本课备课 {path}")
    plan = parse(path)
    require_text(plan, ("learner", "outcome", "difficulty", "presentation"), "备课")
    need(
        plan.get("task_sha256") == task["task_sha256"],
        "任务有变，请核读原件并更新备课与 task_sha256",
    )
    require_text(plan.get("transfer"), ("challenge", "criterion"), "迁移检验")
    route = plan.get("route")
    need(isinstance(route, list) and route, "请按教学顺序填写备课 route")
    covered = set()
    for i, step in enumerate(route, 1):
        require_text(step, ("basis", "teach"), f"备课第 {i} 步")
        items = labels(step.get("items"), f"备课第 {i} 步 items")
        need(items, "每步须对应本课的知识、案例或任务")
        covered.update(items)
    need(
        covered == set(task["items"]),
        f"备课与任务清单有差异 {sorted(covered ^ set(task['items']))}",
    )
    visuals = plan.get("visuals", {})
    need(isinstance(visuals, dict), "备课 visuals 请按图位名填写")
    for name, spec in visuals.items():
        need(MARK.fullmatch(f"[[visual:{name}]]"), f"图位名有误 {name}")
        require_text(spec, ("action", "expected"), f"图示 {name}")
        need(type(spec.get("interactive")) is bool, f"{name} 请指定是否需要交互")
    return plan


def deepen(root, work, task):
    """Snapshot and render the first draft. A repeat call leaves its evidence intact."""
    from board_first import render_board
    from native import preview

    plan = preparation(work, task)
    dest = folder(work, task)
    digest = fingerprint(plan)
    draft_path = dest / "draft.json"
    preview_path = dest / "draft.html"
    notes_path = dest / "deepening.json"
    if not draft_path.exists() or parse(draft_path).get("preparation_sha256") != digest:
        info, board, assets, _ = render_board(root, work, task)
        preview(preview_path, assets, board)
        snapshot = {
            "preparation_sha256": digest,
            "board_sha256": info["board_sha256"],
            "units": info["units"],
        }
        save(draft_path, snapshot)
    else:
        snapshot = parse(draft_path)
    draft = fingerprint(snapshot)
    if not notes_path.exists():
        save(
            notes_path,
            {
                "draft_sha256": draft,
                "revision": "",
                **{lens: {"excerpt": "", "evidence": ""} for lens in LENSES},
                "visuals": {
                    key: {"excerpt": "", "evidence": ""}
                    for unit in snapshot["units"]
                    for key in unit["visuals"]
                },
            },
        )
    return {
        "lesson": task["id"],
        "status": "deepen",
        "preview": str(preview_path),
        "draft_sha256": draft,
        "worksheet": str(notes_path),
        "instructions": "references/workshop.md",
    }


def locate(note, units, label):
    require_text(note, ("excerpt", "evidence"), label)
    excerpt = normalized(note["excerpt"])
    need(
        not MARK.search(note["excerpt"]) and excerpt != normalized(note["evidence"]),
        f"{label} 需要板书原句及独立的核对说明",
    )
    for unit in units:
        if excerpt in normalized(MARK.sub("", unit["body"])):
            return unit["unit"]
    raise ValueError(f"{label} 的摘录不在对应的最终板书中")


def finish(work, task, info, visuals):
    """Only the version digest enters the private guide. No notes go into a lesson."""
    from review import visual_roles

    plan = preparation(work, task)
    path = folder(work, task)
    need(
        (path / "draft.json").is_file() and (path / "deepening.json").is_file(),
        "先运行 deepen 看初稿，再修订板书并填写深化记录",
    )
    snapshot = parse(path / "draft.json")
    notes = parse(path / "deepening.json")
    need(snapshot["preparation_sha256"] == fingerprint(plan), "备课已变，请重新运行 deepen")
    need(
        notes.get("draft_sha256") == fingerprint(snapshot),
        "请核对新初稿并更新深化记录的 draft_sha256",
    )
    require_text(notes, ("revision",), "板书深化")
    units = info["units"]
    anchors = {lens: locate(notes.get(lens), units, lens) for lens in LENSES}
    actual = notes.get("visuals", {})
    need(
        isinstance(actual, dict) and actual.keys() == visuals.keys(),
        "深化记录须逐图核对最终图位与读数",
    )
    for key, goal in plan.get("visuals", {}).items():
        need(key in visuals, f"缺少备课中的图位 {key}，请补齐或重新核实教学设计")
        if goal["interactive"]:
            spec = visuals[key]
            need("interaction" in visual_roles(spec), f"{key} 需要可操作的教学组件")
            if spec.get("engine") == "echarts" and not spec.get("chart_checks"):
                require_text(
                    actual[key], ("manual_check",), f"{key} 图表缺少自动检查，记录实际操作与读数"
                )
    for name, entry in actual.items():
        nearby = [u for u in units if name in u["visuals"]]
        locate(entry, nearby, f"图示 {name}")
    return {
        "sha256": fingerprint([snapshot, notes]),
        "anchors": anchors,
        "revised": info["board_sha256"] != snapshot["board_sha256"],
    }


def next_step(work, task):
    """Give the host a useful next action before a teaching script exists."""
    dest = folder(work, task)
    if not (dest / "preparation.json").is_file():
        return "prepare"
    preparation(work, task)
    if not (work / "boards" / (task["id"] + ".md")).is_file():
        return "write_board"
    if not (dest / "deepening.json").is_file():
        return "deepen"
    if not (work / "guides" / (task["id"] + ".json")).is_file():
        return "revise_board_then_guide"
    return "write_dialogue"
