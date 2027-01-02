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

from collections import deque
import numpy as np
import pytest
ns = _extract("drone/pilot.py", ["Pilot"],
              {"np": np, "deque": deque, "GROUPS": ["steer_L"], "WINDOW": 30, "WIND_DN": "x"})

def test_zero_window_is_not_the_whole_history():
    pilot = object.__new__(ns["Pilot"])
    pilot.hist = deque([np.array([1.0]), np.array([2.0]), np.array([4.0])], maxlen=30)
    assert pilot.count("steer_L", window=2) == 6.0
    for bad in (0, -1):
        with pytest.raises(ValueError):
            pilot.count("steer_L", window=bad)
    with pytest.raises(ValueError):
        pilot.observe([])
