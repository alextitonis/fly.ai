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
import pytest
ns = _extract("drone/jepa_guard.py", ["PlainBrake"],
              {"np": np, "CLOSE": 0.8, "CONE": np.radians(45), "deque": object})
brain = SimpleNamespace(cells=lambda names: [1, 2])

def test_negative_distance_does_not_overbrake():
    brake = ns["PlainBrake"](brain, volts=0.8)
    brake.trees = [SimpleNamespace(distance=-0.8, bearing=0.0)]
    assert brake.extra(None) == []
    brake.trees = [SimpleNamespace(distance=0.4, bearing=0.0)]
    assert brake.extra(None)[0][1] == pytest.approx(0.4)
    for bad in (0.0, -0.8, float("nan")):
        with pytest.raises(ValueError):
            ns["PlainBrake"](brain, volts=bad)
