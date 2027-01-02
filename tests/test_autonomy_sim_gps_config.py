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
ns = _extract("drone/autonomy/sim_backend.py", ["SimGps"],
              {"np": np, "GpsSensor": object, "SimVehicle": object, "GpsFix": object})
v = SimpleNamespace(t=0.0)

def test_impossible_gps_config_is_refused():
    for kw in ({"rate": 0.0}, {"rate": -5.0}, {"noise": -1.0}, {"canopy_factor": 0.0}, {"lost_at": float("nan")}):
        with pytest.raises(ValueError):
            ns["SimGps"](v, 1, **kw)
    assert ns["SimGps"](v, 1).rate == 5.0
