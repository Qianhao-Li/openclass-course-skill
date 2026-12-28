from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from question_view import question_view

def check():
    units = [
        {"title":"第1题", "body":"**题目**\n选择元素。\nA. 1\nB. 2\n\n**关键步骤**\n选 B"},
        {"title":"第 2 题", "body":"直接求和"},
        {"title":"Introduction", "body":"Context"},
        {"title":"Problem 3", "body":"**Problem** Find x\n**Solution** x = 0"},
        {"title":"Experiment", "body":"```md\n**Problem**\n```"},
        {"title":"Exercice 4", "body":"**Énoncé**\nCalculer.\n**Solution**\nUne valeur."},
    ]
    result = question_view(units)
    assert result["check_units"] == [2]
    assert [s["statement"] for s in result["statements"]] == ["选择元素。\nA. 1\nB. 2", "Find x","Calculer."]
    assert question_view([{"body":"**题目**\n**关键步骤**"}])["check_units"] == [1]

if __name__ == "__main__":
    check()
