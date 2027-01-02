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
class _Cmd:
    pass
world = SimpleNamespace(dt=0.01, t=0.0, home=np.zeros(2), pos=np.array([0.0, 0.0, 0.3]), heading=0.0,
                        model=SimpleNamespace(key=lambda name: SimpleNamespace(id=0)),
                        data=SimpleNamespace(qpos=np.zeros(7), time=0.0),
                        control=SimpleNamespace(reset=lambda z: None), crashed=False,
                        move_targets=lambda dt: None)
mujoco = SimpleNamespace(mj_resetDataKeyframe=lambda *a: None, mj_forward=lambda *a: None)
ns = _extract("drone/autonomy/sim_backend.py", ["SimVehicle"],
              {"np": np, "Vehicle": object, "Command": _Cmd, "mujoco": mujoco, "PatrolWorld": object})

def test_impossible_period_is_refused():
    for bad in (0.0, -0.02, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            ns["SimVehicle"](world, period=bad)
    assert ns["SimVehicle"](world, period=0.02).ticks == 2
