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

import numpy as np
import pytest
ns = _extract("flybook/worker/labels.py", ["label"],
              {"np": np, "CHANNELS": ["mate"], "WORD_OF": {"mate": "mate"}})
d = {"hit": [""], "peak": np.array([[0.5]]), "total": np.array([[0.01]])}

def test_unknown_rule_is_refused():
    for rule in (("peek", 0.02), ("peak", float("nan")), ("total", float("inf"))):
        with pytest.raises(ValueError):
            ns["label"](d, rule)
    assert list(ns["label"](d, ("peak", 0.02))) == ["mate"]
    assert list(ns["label"](d, ("total", 0.05))) == ["nothing"]
