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

import sys, types
from collections import deque
import numpy as np
import pytest
smoke = types.ModuleType("smoke")
smoke.SmokeEye = object
smoke.CUTOFF = 0.5
sys.modules.setdefault("smoke", smoke)
class _Detector:
    pass
ns = _extract("drone/autonomy/detect.py", ["SmokeDetector"],
              {"np": np, "deque": deque, "Detector": _Detector, "Detection": tuple, "Camera": object, "Pose": object,
               "__file__": str(Path(__file__).resolve().parent.parent / "drone/autonomy/detect.py")})

def test_impossible_config_is_refused_before_the_model_loads():
    for kw in ({"looks": 0}, {"looks": -1}, {"every": 0}, {"cutoff": float("nan")}, {"max_gap": -1.0}, {"max_gap": float("inf")}):
        with pytest.raises(ValueError):
            ns["SmokeDetector"](**kw)
