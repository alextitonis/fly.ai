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
ns = _extract("drone/autonomy/sim_backend.py", ["SimTruthDetector"],
              {"np": np, "Detector": object, "PatrolWorld": object, "SimVehicle": object, "Camera": object,
               "Pose": object, "Detection": object, "_footprint": lambda p, c: 1.0})

def test_impossible_detector_config_is_refused():
    for kw in ({"hit": -1.0}, {"hit": float("nan")}, {"noise": -0.1}, {"false_per_min": -1.0}):
        with pytest.raises(ValueError):
            ns["SimTruthDetector"](None, None, None, 1, **kw)
    assert ns["SimTruthDetector"](None, None, None, 1).hit == 1.5
