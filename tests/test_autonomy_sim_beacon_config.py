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
ns = _extract("drone/autonomy/sim_backend.py", ["SimBeacon"],
              {"np": np, "Beacon": object, "PatrolWorld": object, "SimVehicle": object, "Sighting": object, "wrap": lambda a: a})

def test_impossible_beacon_config_is_refused():
    for kw in ({"lose": 1.5}, {"lose": float("nan")}, {"rate": 0.0}, {"reach": -1.0}, {"bearing_sd": -1.0}, {"hfov": 0.0}):
        with pytest.raises(ValueError):
            ns["SimBeacon"](None, None, 1, **kw)
    assert ns["SimBeacon"](None, None, 1).lose == 0.2
