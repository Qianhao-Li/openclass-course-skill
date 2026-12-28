"""Round-trip a teacher-led lesson and ensure a legacy question is never reclassified."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from planning import arrange, get, put, run


def exercise(tmp):
    src = tmp / "ratios.md"
    put(src, "# Proportion\n## Change\nRead the baseline, compute the change, then verify it.")
    w = tmp / "course"
    run("discover", w, "--purpose", "personal", src, "--brief", "Teach this to beginners.")
    assert arrange(w)["teaching_style"] == "lecture_first"
    lid = get(w / "plan.json")["lessons"][0]["id"]
    task = get(w / "tasks" / (lid + ".json"))
    path = w / "lessons" / (lid + ".json")
    draft = {
        "id": lid,
        "task_sha256": task["task_sha256"],
        "summary": "区分增量和增长率。",
        "sections": [
            {
                "title": "先找基准",
                "body": "上期 20 件，本期 30 件。",
                "items": [],
                "lecture": {"text": "以时间线的起点为基准，上期对应 20 件。", "items": []},
            },
            {
                "title": "算增长率",
                "body": "增长量为 10 件，增长率为 50%。",
                "items": task["items"],
                "lecture": {
                    "text": "本期比上期多了 10 件。用增量除以上期的 20 件，得到 50%。",
                    "items": task["items"],
                },
                "followups": [
                    {
                        "basis": "除以上期的 20 件",
                        "ask": "为什么不除以本期的 30 件？",
                        "answer": "分母表示比较基准。除以 30 得到的是新增部分占本期总数的比例。",
                    },
                    {
                        "basis": "分母表示比较基准",
                        "ask": "从 30 降回 20，降幅也是 50% 吗？",
                        "answer": "此时基准是 30，降幅为三分之一。",
                    },
                ],
            },
            {
                "title": "验算",
                "body": "20 × 1.5 = 30。",
                "items": [],
                "lecture": {"text": "把上期数量乘以 1.5，正好还原本期的 30 件。", "items": []},
            },
        ],
        "closing": {"text": "先说明比较的起点，再用变动量除以起点的量。"},
    }

    def reject(change):
        bad = deepcopy(draft)
        change(bad)
        put(path, bad)
        assert lid in run("status", w)["remaining"]

    reject(lambda d: d["sections"][0].pop("lecture"))
    reject(lambda d: d["sections"][0].update(turns=[]))
    reject(lambda d: d["sections"][0]["lecture"].update(ask="请讲解。"))
    reject(lambda d: d["sections"][0]["lecture"].update(text="比较基准是什么？先看起点。"))
    reject(lambda d: d["sections"][1]["lecture"].update(items=[]))
    reject(lambda d: d["sections"][1]["followups"][0].update(basis="乘以 1.5"))
    reject(lambda d: d["sections"][1]["followups"][0].update(basis="分母表示比较基准"))
    reject(lambda d: d["sections"][1]["followups"][0].update(answer=""))
    reject(
        lambda d: d["sections"][1]["followups"][0].update(
            answer=d["sections"][1]["lecture"]["text"]
        )
    )
    reject(lambda d: d["sections"][1]["followups"].append(d["sections"][1]["followups"][0]))
    reject(lambda d: d["closing"].update(ask="学到了什么？"))
    put(path, draft)
    run("check", w)
    preview = (w / "checks" / lid / "preview.html").read_text()
    assert "互动组件与公式软件声明" in preview.split("</article>", 1)[0]
    preview = preview.split("<aside>", 1)[1].split("</aside>", 1)[0]
    assert preview.count("<details>") == 2
    assert (
        preview.index("以时间线的起点")
        < preview.index("本期比上期")
        < preview.index("<details>")
        < preview.index("降幅也是")
        < preview.index("把上期数量乘以")
        < preview.index("先说明比较")
    )
    from review_fixture import accept_test_data
    accept_test_data(w)
    run("build", w, tmp / "final")
    expected = ["explain", "explain", "followup", "followup", "explain", "summary"]
    for f in (tmp / "final").rglob("*.ridoc"):
        lesson = run("inspect", f)["lessons"][0]
        steps = run("inspect", f, "--lesson", lesson["id"], "--include-text")["lessons"][0][
            "steps"
        ][2:]
        assert [x["dialogue_kind"] for x in steps] == expected
        assert [x["question"] for x in steps] == [
            "01 · 先找基准",
            "02 · 算增长率",
            "为什么不除以本期的 30 件？",
            "从 30 降回 20，降幅也是 50% 吗？",
            "03 · 验算",
            "本课小结",
        ]
        with ZipFile(f) as z:
            nodes = [json.loads(z.read(n)) for n in z.namelist() if n.startswith("nodes/")]
            ms = {n["id"]: n for n in nodes if n["kind"] == "M"}
            assert len(ms) == 6
            by_prompt = {n["user_message"]: n for n in ms.values()}
            ordered = [by_prompt[step["question"]] for step in steps]
            assert [n["decision_metadata"]["covered_section_ids"] for n in ordered] == [
                ["1"],
                ["2"],
                ["2"],
                ["2"],
                ["3"],
                [],
            ]
            assert [n["assistant_source"] for n in ordered] == [
                "external_authored_" + ("lecture" if k == "explain" else k) for k in expected
            ]
            assert all("board_reply_location" in n["decision_metadata"] for n in ordered[:-1])
            assert all("basis" not in n["decision_metadata"] for n in ordered)
    assert get(path) == draft
    manifest = get(tmp / "final/课程目录.json")["lessons"][0]
    assert (manifest["lectures"], manifest["followups"], manifest["turns"]) == (3, 2, 6)
    # A previously arranged 1.2 batch has neither style field, and the original ask is required context.
    old = tmp / "old"
    run("intake", old, "--purpose", "personal", src)
    inv = get(old / "sources.json")
    inv.pop("teaching_style")
    inv.pop("purpose")
    put(old / "sources.json", inv)
    put(
        old / "plan.json",
        {
            "title": "旧批次",
            "brief": "按原稿完成",
            "source_display": {"mode": "none"},
            "lessons": [
                {
                    "id": "old",
                    "title": "基准",
                    "items": ["base"],
                    "sources": [{"id": "s1", "loc": "L 3"}],
                }
            ],
        },
    )
    assert run("plan", old, code=3)["status"] == "ask_user"
    put(old / "plan.json", {**get(old / "plan.json"), "purpose": "personal"})
    run("plan", old)
    t = get(old / "tasks/old.json")
    from hashlib import sha256
    legacy = {k: v for k, v in t.items() if k not in ("purpose", "task_sha256", "order")}
    assert sha256(json.dumps(legacy, sort_keys=True, ensure_ascii=False).encode()).hexdigest() == t["task_sha256"]
    put(
        old / "lessons/old.json",
        dict(
            id="old",
            task_sha256=t["task_sha256"],
            summary="基准",
            sections=[
                dict(
                    title="举例",
                    body="起点为 20。",
                    items=["base"],
                    turns=[dict(ask="原来有多少？", answer="20 件。", items=["base"])],
                )
            ],
            closing=dict(ask="如何比较？", answer="先找起点。"),
        ),
    )
    from review_fixture import accept_test_data
    accept_test_data(old)
    run("build", old, tmp / "legacy")
    with ZipFile(tmp / "legacy/课程包.ridoc") as z:
        ms = [json.loads(z.read(n)) for n in z.namelist() if "/m_" in n]
        assert {n["user_message"] for n in ms} == {"原来有多少？", "如何比较？"}
        assert all(n["assistant_source"] == "external_authored" for n in ms)
    print(
        "Verified teacher-first sequence, two linked questions, direct transitions, recap, anchors and legacy prompts."
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
