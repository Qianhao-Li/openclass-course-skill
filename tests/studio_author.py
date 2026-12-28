"""Exercise the real Studio classroom tools with a synthetic, offline lesson and a fixed dialogue."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from board_first import ZH, assert_history
from design import blueprint
from flow import flow
from planning import arrange, get, put, run
from review_fixture import deepened, prepared


def exercise(tmp):
    w = tmp / "lesson"
    goal = "改变系数，辨认函数的开口方向与不动点。"
    question = "给定 $f(x)=ax^2-1$，哪些点的函数值不随 $a$ 变化？"
    design = blueprint()
    design.update(learner="已会代入求值", target=goal)
    design["modules"] = [
        {
            "id": "curve",
            "title": "函数图象与不动点",
            "goal": goal,
            "tags": ["函数图象"],
            "items": ["不动点"],
            "exercise": question,
            "check": "核对零和负系数",
        }
    ]
    design["final"].update(
        requires=["curve"],
        title="改变常数项",
        goal="找到新的不动点",
        check="代入零验算",
        exercise="若常数项为 2，重新找出共同点。",
        tags=["函数图象"],
    )
    run("discover", w, "--purpose", "personal", "--mode", "goal", "--brief", goal)
    arrange(w, title="系数与图象", mode="goal", design=design)
    k = get(w / "plan.json")["lessons"][0]["id"]
    initial = flow("start", w, k)
    assert "math" in initial["board"]["groups"]
    (w / "authoring" / k / "preparation.json").unlink()
    prepared(
        w,
        k,
        visuals={
            "graph": {
                "interactive": True,
                "action": "调节 a",
                "expected": "横坐标为零时纵坐标不变",
            }
        },
    )
    ops = tmp / "input.json"

    def do(calls, base=None, ok=True):
        put(ops, {"calls": calls, "base": base, "teaching_level": 2})
        return flow("board", w, k, ops, ok=ok)

    guide = do([{"tool": "visual_guide", "arguments": {"topic": "math"}}])
    assert "OCCurve" in guide["results"][0]["syntax"] and not (w / "boards" / (k + ".md")).exists()
    fig = {
        "engine": "json-render",
        "title": "系数与曲线",
        "purpose": "比较图象的公共点",
        "description": "观察纵轴上的交点，再比较横坐标为 1 时的值。",
        "payload": {"kind": "curve", "formula": "x^2-1", "x": [-2, 2], "y": [-4, 4]},
    }
    prompt = "# 系数与图象\n\n## 观察公共点\n\n**题目**\n\n" + question
    first = do(
        [
            {
                "tool": "illustrate",
                "id": "graph",
                "arguments": {"markdown": prompt, "figure": fig},
            }
        ]
    )
    v = first["board_sha256"]
    files = [w / "boards" / (k + ext) for ext in (".md", ".json")]
    original = [f.read_bytes() for f in files]
    read = {"tool": "read_board", "id": "graph"}
    change = {
        "tool": "revise_visual",
        "id": "graph",
        "arguments": {
            "replacement": {
                **fig,
                "payload": {
                    **fig["payload"],
                    "formula": "a*x^2-1",
                    "parameters": [{"name": "a", "initial": 1, "min": -2, "max": 2, "step": 0.5}],
                },
            }
        },
    }
    do([change], v, ok=False)  # no read
    do(
        [
            read,
            {"tool": "revise_visual", "id": "graph", "arguments": {"state_json": '{"b":2}'}},
        ],
        v,
        ok=False,
    )
    do([{"tool": "chat", "arguments": {"reply": "unexpected"}}], v, ok=False)
    do(
        [
            {"tool": "write", "arguments": {"markdown": "本段不应落入正式板书。"}},
            {
                "tool": "illustrate",
                "id": "invalid",
                "arguments": {
                    "markdown": "无效的函数",
                    "figure": {
                        **fig,
                        "payload": {**fig["payload"], "formula": "unknown"},
                    },
                },
            },
        ],
        v,
        ok=False,
    )
    assert original == [f.read_bytes() for f in files]
    explanation = (
        "**关键步骤**\n\n调节 $a$，看曲线与纵轴的交点。"
        "把 $x=0$ 代入，得到 $f(0)=-1$。\n\n## 检验唯一性\n\n"
        "当 $x\\ne0$ 时，取 $a=1$ 和 $a=0$ 所得函数值之差为 $x^2>0$。"
        "因此所有图象的唯一公共点是 $(0,-1)$。\n\n"
        "$$\n\\begin{aligned}\nf(0)&=a\\cdot 0^2-1\\\\\n&=-1.\n\\end{aligned}\n$$"
    )
    final = do([read, change, {"tool": "write", "arguments": {"markdown": explanation}}], v)
    assert final["ids"] == ["graph"] and final["results"][1]["controls"][0]["state"] == "/a"
    do([{"tool": "write", "arguments": {"markdown": "stale"}}], v, ok=False)
    assert flow("board", w, k)["board_sha256"] == final["board_sha256"]
    draft = flow("draft", w, k)
    assert [r[2] for r in draft["outline"]] == [["graph"], []]
    assert draft["read"]["figures"][0]["sliders"][0]["n"] > 2
    deepened(w, k, "观察公共点", visuals={"graph": "看曲线与纵轴的交点"})
    ready = flow("guide", w, k)
    a = "先沿纵轴看交点。横坐标取零，平方项就消失了，所以无论系数怎样调，交点都停在负一。"
    b = "再挑一个不在纵轴上的点。把系数从零调到一，函数值增加了横坐标的平方，因而它不可能保持不动。"
    close = "先用代入找到共同点，再用不同的系数排除其余点。"
    put(
        ops,
        {
            "guide_sha256": ready["guide_sha256"],
            "summary": goal,
            "teaching_language": "zh",
            "lectures": [[1, [1], a], [2, [], b]],
            "closing": close,
        },
    )
    talk = flow("talk", w, k, ops)
    qa = {
        "unit": 1,
        "basis": "平方项就消失了",
        "ask": "系数等于零时还是抛物线吗？",
        "answer": "这时整项都消失，图象是经过这个点的水平直线。",
        "value": "识别退化成直线的情况。",
    }
    put(ops, {"lecture_sha256": talk["lecture_sha256"], "questions": [qa]})
    flow("questions", w, k, ops)
    result = flow("batch", w, k, "--jobs", "1")
    assert not result["errors"], result
    check = w / "checks" / k
    with ZipFile(check / "lesson.ridoc") as arc:
        pkg = json.loads(arc.read("package.json"))
        graph = pkg["lessons"][pkg["lesson_order"][0]]
        assert_history(
            arc,
            graph,
            [
                ("explain", ZH[0], a),
                ("followup", qa["ask"], qa["answer"]),
                ("explain", ZH[1], b),
                ("summary", ZH[2], close),
            ],
        )
        docs = [json.loads(arc.read(n)) for n in arc.namelist() if n.startswith("documents/")]
        (nodes,) = [d["content_json"]["content"] for d in docs if d["content_text"].strip()]
        (i,) = [j for j, n in enumerate(nodes) if n["type"] == "interactiveVisualBlock"]
        assert 0 < i < len(nodes) - 1
        spec = json.loads(arc.read("assets/" + nodes[i]["attrs"]["artifactHash"]))
        assert all(
            "assets/" + digest in arc.namelist() for digest in spec["dependencies"].values()
        )
        assert spec["spec"]["engine"] == "json-render"
    # An existing specialist view can share a board without changing an earlier OC block.
    message_bytes = [(w / t / (k + ".json")).read_bytes() for t in ("lessons", "questions")]
    specialist = {
        "preset": "slider",
        "input": ["系数", -1, 1, 0.5, 0],
        "outputs": [["横坐标为 2 时的函数值", "4*x-1", 1, ""]],
        "title": "选另一个点",
        "description": "调节系数，观察函数值。",
        "purpose": "检查代入计算。",
    }
    more = do(
        [
            {
                "tool": "illustrate",
                "id": "sample",
                "arguments": {"markdown": "再检验 $x=2$。", "figure": specialist},
            }
        ],
        final["board_sha256"],
    )
    assert more["ids"] == ["graph", "sample"]
    assert get(files[1])["visuals"]["sample"]["preset"] == "slider"
    assert message_bytes == [
        (w / t / (k + ".json")).read_bytes() for t in ("lessons", "questions")
    ]
    run("listen", w, k, code=2)
    print("Studio write, illustrate, read, revise, offline curve, anchors and dialogue verified.")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp))
