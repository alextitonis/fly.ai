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

from types import SimpleNamespace
import numpy as np
g = SimpleNamespace(GESTURES=["still", "swipe left", "swipe right"])
ns = _extract("drone/reflex.py", ["says", "score"], {"np": np, "g": g, "DEAD": 3.0})

def test_absent_gesture_is_zero_not_nan():
    got = ns["score"](np.array([0.0, 0.5]), np.array([0, 0]))
    assert got["by_gesture"]["swipe left"] == {"right": 0.0, "left": 0.0, "signal": 0.0}
    assert got["turns_right_way"] == 0.0 and got["still_turns"] == 0.0
