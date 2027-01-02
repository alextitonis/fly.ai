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

import pytest
ns = _extract("flybook/worker/market.py", ["learning_of"],
              {"ALL_LEARNING": {"dopamine": True, "memory": True, "tubes": True}})
learning_of = ns["learning_of"]

def test_contradictory_or_empty_spec_is_refused():
    for spec in ("none,dopamine", "", "  ", "none,all"):
        with pytest.raises(ValueError):
            learning_of(spec)
    assert learning_of("none") == {"dopamine": False, "memory": False, "tubes": False}
    assert learning_of("dopamine,tubes") == {"dopamine": True, "memory": False, "tubes": True}
