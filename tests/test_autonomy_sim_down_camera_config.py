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
ns = _extract("drone/autonomy/sim_backend.py", ["SimDownCamera"],
              {"np": np, "Camera": object, "SimVehicle": object, "forest": SimpleNamespace(EYE_FOVY=90.0), "mujoco": object})
v = SimpleNamespace(t=0.0)

def test_impossible_camera_config_is_refused():
    for kw in ({"fps": 0.0}, {"fps": -5.0}, {"fps": float("nan")}, {"width": 0}, {"height": 0}):
        with pytest.raises(ValueError):
            ns["SimDownCamera"](v, **kw)
    assert ns["SimDownCamera"](v, fps=5.0).fps == 5.0
