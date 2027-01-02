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
ns = _extract("drone/autonomy/sim_backend.py", ["SimBattery"],
              {"np": np, "Battery": object, "SimVehicle": object})
v = SimpleNamespace(t=0.0, parked=False, last_cmd=SimpleNamespace(climb=0.0))

def test_impossible_battery_config_is_refused_and_level_clamped():
    for args in ((0.0, 60.0), (600.0, 0.0), (600.0, 60.0, 1.5), (float("nan"), 60.0)):
        with pytest.raises(ValueError):
            ns["SimBattery"](v, *args)
    bat = ns["SimBattery"](v, 600.0, 60.0, start=0.1)
    v.t = 100000.0
    assert bat.level() == 0.0
