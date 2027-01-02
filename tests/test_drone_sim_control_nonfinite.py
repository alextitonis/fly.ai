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
ns = _extract("drone/sim/control.py", ["euler", "Controller"],
              {"np": np, "G": 9.81, "MAX_TILT": np.radians(25), "MAX_SPEED": 1.5, "MAX_CLIMB": 1.0, "MAX_YAW": 3.0})
gear = np.zeros((4, 6)); gear[0, 2] = gear[1, 3] = gear[2, 4] = gear[3, 5] = 1.0
model = SimpleNamespace(body=lambda name: SimpleNamespace(mass=np.array([0.03])),
                        actuator_gear=gear, actuator_ctrlrange=np.tile([-10.0, 10.0], (4, 1)))
data = SimpleNamespace(xpos=np.zeros((1, 3)), cvel=np.zeros((1, 6)),
                       xquat=np.array([[1.0, 0.0, 0.0, 0.0]]), qvel=np.zeros(6))

def test_nonfinite_command_does_not_poison_height():
    ctl = ns["Controller"](model)
    assert np.isfinite(ctl(data, 0, 0.5, 0.0, 0.0, 0.01)).all()
    z = ctl.z_target
    for bad in [(float("nan"), 0.0, 0.0, 0.01), (0.0, float("inf"), 0.0, 0.01), (0.0, 0.0, 0.0, -0.01), (0.0, 0.0, 0.0, float("nan"))]:
        with pytest.raises(ValueError):
            ctl(data, 0, *bad)
    assert ctl.z_target == z
    with pytest.raises(ValueError):
        ctl.reset(float("nan"))
    assert np.isfinite(ctl(data, 0, 0.5, 0.0, 0.0, 0.01)).all()
