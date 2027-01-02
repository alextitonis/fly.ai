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
ns = _extract("flybook/worker/mating.py", ["_placed", "brain_pairs"], {"np": np, "REACH": 0.5})
pool = {
    "a": {"id": "a", "owner": "o1", "patch_id": "p", "x": 0.5, "y": 0.5},
    "half": {"id": "half", "owner": "o2", "patch_id": "p", "x": 0.5, "y": None},
    "nan": {"id": "nan", "owner": "o3", "patch_id": "p", "x": float("nan"), "y": 0.5},
    "b": {"id": "b", "owner": "o4", "patch_id": "p", "x": 0.6, "y": 0.5},
}

def test_half_written_positions_are_skipped():
    pairs = ns["brain_pairs"](["a", "half", "nan"], pool)
    assert [(x["id"], y["id"]) for x, y in pairs] == [("a", "b")]
