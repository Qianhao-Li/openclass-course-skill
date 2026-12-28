"""Only invented sources and synthetic review records, never used for real courses."""

import json
import re
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from planning import CLI, get, put, run
from review_fixture import deepened, prepared, request, submit_inventory

ORIGINAL = "PRIVATE_PARCEL: A courier charges 5 per delivery plus a depot fee of 12. Find the price for nine deliveries."
CREDIT = "Demo Author · Measuring Notes · permission for this lesson"
EXERCISE = "A lab reserves 3 mL, then uses 2 mL per test. How much for four tests?"
RESULT = "Four tests use 8 mL. Adding the reserve gives 11 mL."


def purposes(tmp):
    for cmd in ("discover", "intake"):
        for tail in (["--pick"], ["missing.pdf"], ["https://github.com/example/no-fetch"]):
            work = tmp / "untouched"
            pending = run(cmd, work, *tail, code=3)
            assert pending["status"] == "ask_user" and len(pending["questions"]) == 1
            assert all(word in pending["message"] for word in ("个人学习", "公共传播"))
            assert not work.exists()
    for mode in ("goal", "problems"):
        assert (
            run("discover", tmp / "untouched", "--mode", mode, "--brief", "Help", code=3)["status"]
            == "ask_user"
        )
    assert (
        run("discover", tmp / "untouched", "--purpose", "personal", "--purpose", "public", code=3)[
            "status"
        ]
        == "ask_user"
    )
    old = tmp / "legacy"
    old.mkdir()
    put(old / "sources.json", {"files": {}})
    put(old / "plan.json", {"source_display": {"mode": "none"}})
    for cmd in ("plan", "status", "arrange", "check", "audit"):
        assert run(cmd, old, code=3)["status"] == "ask_user"
    assert run("build", old, tmp / "blocked", code=3)["status"] == "ask_user"
    put(old / "sources.json", {"files": {}, "purpose": "public"})
    run("plan", old, code=2)
    assert not (old / "tasks").exists()


def card(kind, origin, skill):
    return dict(
        kind=kind,
        origins=[origin],
        use="replace",
        skill=skill,
        difficulty="Two arithmetic steps",
        check="Predict zero and verify a second input.",
    )


def config(w, materials):
    d = get(w / "intent.json")
    assert d["purpose"] == "public"
    d.update(title="Plan laboratory supplies", source_display={"mode": "none"})
    d["publication"].update(audience="Share with the class", materials=materials)
    d["publication"]["inputs"] = {
        k: "Synthetic input, private evidence" for k in d["publication"]["inputs"]
    }
    d["design"] = dict(
        learner="Can add and multiply",
        target="Predict consumption and justify a bound",
        modules=[
            dict(
                id="model",
                title="Reserve and consumption",
                goal="Calculate a total",
                check="Test zero and four",
                items=list(materials) or ["model"],
                exercise=EXERCISE,
            )
        ],
        final=dict(
            title="Make a decision",
            requires=["model"],
            goal="Find the maximum number",
            check="Test the next integer",
            items=["bound"],
            exercise="A 17 mL vial needs a reserve of 5 mL. Each run uses 3 mL. How many fit?",
        ),
    )
    return d


def write_drafts(w):
    for i, row in enumerate(get(w / "plan.json")["lessons"]):
        key = row["id"]
        path = w / "tasks" / (key + ".json")
        t = get(path)
        assert t["purpose"] == "public" and not t["design"]["questions"]
        for forbidden in (
            "PRIVATE_",
            "private evidence",
            "PRIVATE-BRIEF",
            "originals",
            "licence-file",
        ):
            assert forbidden not in path.read_text()
        body = t["design"]["exercise"]
        answer = (
            "Four fit. Five runs would use 20 mL, exceeding the 17 mL capacity." if i else RESULT
        )
        if not i:
            body += (
                "\n\nStart with the reserve. Vary the number of tests.\n\nAt zero tests, keep 3 mL."
            )
        d = dict(
            id=key,
            task_sha256=t["task_sha256"],
            summary=t["goal"],
            teaching_language="en",
            sections=[
                dict(
                    title="Check both endpoints",
                    body=body,
                    items=t["items"],
                    lecture=dict(items=t["items"], text=answer),
                )
            ],
            closing={"text": "Verify the baseline and the change per test."},
            public_work={},
        )
        for name, c in t["publication"]["materials"].items():
            proof = dict(sample=EXERCISE, check=RESULT)
            if name == "reserve":
                proof.update(sample="Start with the reserve.")
            if name == "slider":
                d["sections"][0]["body"] += "\n\n[[visual:volume]]"
                proof.update(
                    visual="volume",
                    sample="Vary the number of tests.",
                    check="At zero tests, keep 3 mL.",
                )
                d["visuals"] = dict(
                    volume=dict(
                        title="Sample volume",
                        description="Volume in mL",
                        purpose="Change the test count.",
                        engine="parameter",
                        payload={
                            "input": {
                                "label": "Tests",
                                "min": 0,
                                "max": 6,
                                "initial": 1,
                                "step": 1,
                            },
                            "outputs": [{"label": "Total", "expression": "3+2*x", "digits": 0}],
                        },
                    )
                )
            d["public_work"][name] = proof
        put(w / "lessons" / (key + ".json"), d)


def textbook(tmp):
    w = tmp / "book"
    src = tmp / "PRIVATE_BOOK.md"
    put(
        src,
        "# PRIVATE_BOOK\n## PRIVATE_SAMPLE\n" + ORIGINAL + "\n## A note\nStart with the reserve.",
    )
    run("discover", w, src, "--purpose", "public", "--brief", "PRIVATE-BRIEF")
    assert run("arrange", w, code=3)["status"] == "ask_user"  # optional source visibility
    cards = dict(
        lab={**card("exercise", "s1.2", "Model a fixed and a variable term"), "avoid": [ORIGINAL]},
        slider=card("experiment", "s1.2", "Observe the intercept"),
        reserve={
            **card("explanation", "s1.3", "Recognize the baseline"),
            "use": "licensed",
            "basis": "licence-file grants course distribution",
            "credit": CREDIT,
        },
    )
    d = config(w, cards)
    for mutate in (
        lambda x: x.update(purpose="personal"),
        lambda x: x["publication"]["inputs"].clear(),
        lambda x: x["publication"]["materials"].pop("reserve"),
        lambda x: x["design"]["modules"][0]["items"].remove("lab"),
        lambda x: x["publication"]["materials"]["reserve"].pop("credit"),
        lambda x: x["publication"]["materials"]["reserve"].pop("basis"),
        lambda x: x["publication"]["materials"]["slider"].update(use="delete"),
    ):
        bad = deepcopy(d)
        mutate(bad)
        put(w / "intent.json", bad)
        run("arrange", w, code=2)
        assert not (w / "plan.json").exists()
    put(w / "intent.json", d)
    planned = run("arrange", w)
    assert planned["lessons"] == planned["covered"] == planned["replacements"] == 2
    assert planned["materials"] == 3
    assert len(get(w / "course-map.json")["coverage"]["s1.2"]) == 2
    write_drafts(w)
    rows = get(w / "plan.json")["lessons"]
    a, b = [r["id"] for r in rows]
    path = w / "lessons" / (a + ".json")
    good = get(path)
    for mutate in (
        lambda x: x["public_work"].pop("lab"),
        lambda x: x["public_work"]["lab"].update(sample="Never delivered"),
        lambda x: x["public_work"]["lab"].update(check="Missing answer"),
        lambda x: x["public_work"]["slider"].update(visual="missing"),
        lambda x: x["sections"][0].update(
            body="Omitted for copyright reasons.\n\n[[visual:volume]]"
        ),
        lambda x: x["sections"][0]["lecture"].update(text="Please see the textbook."),
    ):
        bad = deepcopy(good)
        mutate(bad)
        put(path, bad)
        assert a in run("status", w)["remaining"]
    put(path, good)
    other = w / "lessons" / (b + ".json")
    clean = get(other)
    put(other, {**clean, "closing": {"text": ORIGINAL}})
    assert b in run("status", w)["remaining"]
    put(other, clean)
    # The board-first path must keep the same public safeguards and attribution.
    good = dict(good)
    unit = good.pop("sections")[0]
    put(w / "boards" / (a + ".md"), "# Demonstration\n\n" + unit["body"])
    aux = w / "boards" / (a + ".json")
    put(aux, {"visuals": good.pop("visuals")})
    prepared(
        w,
        a,
        visuals={
            "volume": {
                "interactive": True,
                "action": "Change count",
                "expected": "Total grows by 2 per test.",
            }
        },
    )
    deepened(w, a, "Start with the reserve.", visuals={"volume": "Vary the number of tests."})
    guided = run("guide", w, a)
    good.update(
        guide_sha256=guided["guide_sha256"],
        lectures=[{"unit": 1, "request": "Walk me through this demonstration.", **unit["lecture"]}],
        closing={**good["closing"], "request": "Summarize the key steps."},
    )
    put(path, good)
    run("listen", w, a)
    for wrong in ({"public_work": {}}, {"closing":{**good["closing"], "text": ORIGINAL}}):
        put(path, {**good, **wrong})
        run("listen", w, a, code=2)
    put(path, good)
    assert run("check", w)["passed"] == 2
    assert next(iter(get(w / "checks" / a / "check.json")["visuals"].values()))["interactions"]
    run("audit", w, code=2)
    for key in (a, b):
        q, inventory = request(w, key)
        if key == a:
            put(q / "incomplete.json", {**inventory, "entries": inventory["entries"][1:]})
            run("inventory", w, key, q / "incomplete.json", code=2)
        report = submit_inventory(w, key, q, inventory)
        for field in ("equivalence", "originality_and_rights", "required_credits"):
            bad = deepcopy(report)
            bad["checks"][field] = ""
            put(q / "bad.json", bad)
            run("record", w, key, q / "bad.json", code=2)
        put(q / "good.json", report)
        run("record", w, key, q / "good.json")
    out = tmp / "delivered"
    assert not run("status", w)["ready_to_build"]
    run("build", w, out, code=2)
    run("build", w, out, "--partial", code=2)
    template = get(Path(run("audit", w)["template"]))
    data = {k: v or "synthetic comparison" for k, v in template.items()}
    data.update(status="pass", reviewer="test-reviewer")
    for patch in ({"reviewer": "test-writer"}, {"coverage": ""}, {"request": "stale"}):
        put(w / "report.json", {**data, **patch})
        run("audit", w, w / "report.json", code=2)
    put(w / "report.json", data)
    assert run("audit", w, w / "report.json")["status"] == "pass"
    assert run("status", w)["ready_to_build"]
    run("build", w, out)
    assert get(out / "课程目录.json")["purpose"] == "public"
    assert len(run("inspect", out / "课程包.ridoc")["lessons"]) == 2
    credits = 0
    for f in out.rglob("*"):
        if not f.is_file():
            continue
        if f.suffix == ".ridoc":
            with ZipFile(f) as z:
                raw = b"\n".join(z.read(n) for n in z.namelist())
            if CREDIT.encode() in raw:
                assert EXERCISE.encode() in raw and RESULT.encode() in raw
                credits += 1
        else:
            raw = f.read_bytes()
        for forbidden in (
            "PRIVATE_",
            "private evidence",
            "PRIVATE-BRIEF",
            "licence-file",
            "public_work",
        ):
            assert forbidden.encode() not in raw, f
    assert credits == 2
    assert CREDIT in (w / "checks" / a / "preview.html").read_text()
    put(path, {**good, "summary": "A changed summary."})
    assert not run("status", w)["ready_to_build"]
    run("build", w, tmp / "changed", code=2)
    put(path, good)
    d["publication"]["audience"] = "A changed audience"
    put(w / "intent.json", d)
    run("build", w, tmp / "stale", code=2)
    run("arrange", w)
    assert len(run("status", w)["remaining"]) == 2


def documented_example(tmp):
    guide = (CLI.parents[1] / "references/publication.md").read_text()
    intent, snippet = [json.loads(s) for s in re.findall(r"~~~json\n(.*?)\n~~~", guide, re.S)]
    source = tmp / "sample.md"
    put(source, "# 运费\n## 运输费用\n" + ORIGINAL)
    w = tmp / "example"
    run("discover", w, source, "--purpose", "public", "--brief", intent["brief"])
    put(w / "intent.json", intent)
    assert run("arrange", w)["lessons"] == 2
    key = get(w / "plan.json")["lessons"][0]["id"]
    task = get(w / "tasks" / (key + ".json"))
    board = re.search(r"~~~markdown\n(.*?)\n~~~", guide, re.S).group(1)
    prepared(w, key)
    put(w / "boards" / (key + ".md"), board)
    deepened(w, key, snippet["public_work"]["reserve"]["sample"])
    guided = run("guide", w, key)
    put(
        w / "lessons" / (key + ".json"),
        dict(
            id=key,
            task_sha256=task["task_sha256"],
            summary=task["goal"],
            guide_sha256=guided["guide_sha256"],
            **snippet,
        ),
    )
    assert run("listen", w, key)["lectures"] == 1
    assert run("check", w, key)["passed"] == 1
    preview = (w / "checks" / key / "preview.html").read_text()
    assert preview.index("开始讲第一节") < preview.index("请总结这节课")
    assert 'data-teaching="followup"' not in preview


def problems_and_goals(tmp):
    w = tmp / "bank"
    src = tmp / "PRIVATE_TEST.json"
    put(src, [{"question": ORIGINAL}])
    run("discover", w, src, "--purpose", "public", "--mode", "problems", "--brief", "PRIVATE-BRIEF")
    data = get(w / "problems.json")
    data["questions"][0].update(
        skills=["model"],
        difficulty=2,
        parts=["set up", "evaluate"],
        cue="base",
        trap="counting twice",
        solutions=[dict(method="add", idea="fixed plus variable", answer="57", verify="57-12=45")],
    )
    put(w / "problems.json", data)
    cards = {"lab": card("exercise", "s1q1:1", "Model and evaluate")}
    d = config(w, cards)
    d["reviewed"] = ["s1"]
    put(w / "intent.json", d)
    run("arrange", w, code=2)
    cards["lab"]["origins"].append("s1q1:2")
    put(w / "intent.json", d)
    run("arrange", w)
    write_drafts(w)
    assert not run("status", w)["remaining"]
    key = get(w / "plan.json")["lessons"][0]["id"]
    p = w / "lessons" / (key + ".json")
    draft = get(p)
    draft["sections"][0]["body"] += "\n\n" + ORIGINAL
    put(p, draft)
    assert key in run("status", w)["remaining"]
    w = tmp / "goal"
    run("discover", w, "--purpose", "public", "--mode", "goal", "--brief", "From scratch")
    put(w / "intent.json", config(w, {}))
    run("arrange", w)
    write_drafts(w)
    assert not run("status", w)["remaining"]


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        root = Path(folder)
        purposes(root)
        documented_example(root)
        textbook(root)
        problems_and_goals(root)
    print(
        "Verified purpose before access, replacements, required credits, fresh reviews, public RIDOC and private data isolation."
    )
