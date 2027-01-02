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
ns = _extract("drone/eyes.py", ["use_cameras"],
              {"np": np, "ALL_CAMERAS": {"front": 0.0, "left": 1.57}, "CAMERAS": {"front": 0.0}})

def test_unknown_camera_keeps_the_fitted_ones():
    with pytest.raises(ValueError):
        ns["use_cameras"](("front", "nope"))
    assert ns["CAMERAS"] == {"front": 0.0}
    with pytest.raises(ValueError):
        ns["use_cameras"](())
    assert ns["CAMERAS"] == {"front": 0.0}
    ns["use_cameras"](("left",))
    assert ns["CAMERAS"] == {"left": 1.57}
