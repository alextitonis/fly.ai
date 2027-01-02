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

import math
import pytest
ns = _extract("flybook/worker/minds.py", ["recall"], {"math": math})
recall = ns["recall"]
mem = [{"state": [0.0, 0.0, 0.0, 0.0], "action": "buy", "reward": -0.1}]

def test_impossible_k_is_refused():
    for k in (0, -3):
        with pytest.raises(ValueError):
            recall({"traits": {"k": k}, "memory": mem}, [0.0] * 4, "buy")
    assert recall({"traits": {"k": 3}, "memory": mem}, [0.0] * 4, "buy") == (-0.1, 1)

def test_nonfinite_memory_does_not_poison_the_mean():
    bad = mem + [{"state": [float("nan")] * 4, "action": "buy", "reward": float("nan")}]
    assert recall({"traits": {"k": 3}, "memory": bad}, [0.0] * 4, "buy") == (-0.1, 1)
