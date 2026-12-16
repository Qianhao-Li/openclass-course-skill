"""Synthetic review records for temporary, invented test material only. Not installed with the skill."""

from planning import get, put, run


def request(work, key, response=None):
    args = ["review", work, key, "--author", "test-writer", "--subject", "math"]
    if response:
        args += ["--response", response]
    result = run(*args)
    assert result["status"] == "awaiting_inventory"
    q = work / "reviews" / key
    source = get(q / "sources-only.json")
    assert not ({"sections", "items", "prior"} & source.keys())
    inventory = source["inventory_template"]
    inventory["reviewer"] = "test-reviewer"
    for r in inventory["read"]:
        r["boundary"] = f"Synthetic test scope {r['ref']}"
    if "assignment" in source:
        for i, row in enumerate(inventory["entries"]):
            row.update(label=f"exercise{i}", location="fixture", expected="test evidence")
    else:
        inventory["entries"] = [
            {"label": "exercise", "ref": 1, "location": "test section", "expected": "test evidence"}
        ]
    return q, inventory


def submit_inventory(work, key, q, inventory):
    put(q / "test-inventory.json", inventory)
    assert run("inventory", work, key, q / "test-inventory.json")["status"] == "awaiting_review"
    report = get(q / "form.json")
    report["status"] = "pass"
    for row in inventory["entries"]:
        report["coverage"][row["label"]] = {"sections": [1], "evidence": "synthetic fixture"}
    for f in ("sections", "visuals", "checks", "resolved"):
        report[f] = {k: "synthetic evidence " + k for k in report[f]}
    for k in report["items"]:
        report["items"][k] = [
            i for i, s in enumerate(get(q / "pending.json")["sections"], 1) if k in s["items"]
        ]
    return report


def accept_test_data(work):
    for row in get(work / "plan.json")["lessons"]:
        key = row["id"]
        q, inv = request(work, key, "Updated test plan or display preferences.")
        report = submit_inventory(work, key, q, inv)
        put(q / "test-report.json", report)
        assert run("record", work, key, q / "test-report.json")["status"] == "pass"
