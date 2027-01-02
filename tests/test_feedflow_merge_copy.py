import ast
from pathlib import Path

def _extract(rel, names, ns):
    tree = ast.parse((Path(__file__).resolve().parent.parent / rel).read_text())
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names), names
    for n in nodes:
        n.decorator_list = []
    exec(compile(ast.Module(body=nodes, type_ignores=[]), rel, "exec"), ns)
    return ns

ns = _extract("flybook/worker/feedflow.py", ["merge"], {})

def test_merge_with_nothing_left_copies():
    b = {"target": {"FLY": 0.5}, "threat": {}, "why": {"FLY": [{"from": "x"}]}}
    out = ns["merge"](None, b)
    out["target"]["FLY"] = 9.0
    out["why"]["FLY"].append({"from": "y"})
    assert b["target"]["FLY"] == 0.5 and len(b["why"]["FLY"]) == 1
    assert ns["merge"]({"target": {}, "threat": {}, "why": {}}, b)["target"] == {"FLY": 0.5}
