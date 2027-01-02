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
ns = _extract("drone/eyes.py", ["merged"],
              {"np": np, "SEAM": 0.05, "_wrap": lambda a: float((a + np.pi) % (2 * np.pi) - np.pi)})

def test_invalid_pieces_are_refused():
    for bad in ([(float("nan"), 0.1)], [(0.0, 0.0), (0.01, 0.0)], [(0.0, -0.1), (0.01, 0.2)], [(0.0, float("inf"))]):
        with pytest.raises(ValueError):
            ns["merged"](bad)
    assert ns["merged"]([(0.0, 0.1), (0.12, 0.1)]) == [(0.06, 0.2)]
