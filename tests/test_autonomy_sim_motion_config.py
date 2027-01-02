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
ns = _extract("drone/autonomy/sim_backend.py", ["SimMotion"],
              {"np": np, "MotionSensor": object, "SimVehicle": object, "Motion": object, "wrap": lambda a: a})
v = SimpleNamespace(period=0.02, parked=True, t=0.0, w=SimpleNamespace(heading=0.0))

def test_impossible_motion_config_is_refused():
    for kw in ({"tau": -30.0}, {"tau": 0.0}, {"tau": float("nan")}, {"flow_noise": -0.1}, {"scale": float("inf")}):
        with pytest.raises(ValueError):
            ns["SimMotion"](v, 1, **kw)
    assert ns["SimMotion"](v, 1).tau == 30.0
