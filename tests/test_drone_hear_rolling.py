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
ns = _extract("drone/hear.py", ["rolling"], {"np": np})
rolling = ns["rolling"]

def test_rolling_refuses_impossible_window_or_column():
    trace = np.ones((2, 5, 3), int)
    assert rolling(trace, [0, 1], 3).tolist() == [6, 6]
    for cols, window in [([0], 0), ([0], -1), ([0], 6), ([-1], 3), ([3], 3)]:
        with pytest.raises(ValueError):
            rolling(trace, cols, window)
