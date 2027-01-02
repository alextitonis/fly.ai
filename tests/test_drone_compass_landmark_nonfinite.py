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
ns = _extract("drone/compass.py", ["wrap", "landmark"],
              {"np": np, "FIELD": 170.0, "WIDTH": 20.0, "DRIVE": 0.5})
landmark = ns["landmark"]

def test_nonfinite_heading_is_no_drive():
    deg = np.array([-60.0, 0.0, 60.0, float("nan")])
    assert np.isfinite(landmark(deg, 0.0)).all() and landmark(deg, 0.0)[1] > 0
    assert landmark(deg, 0.0)[3] == 0.0
    assert not landmark(deg, float("nan")).any()
    assert not landmark(deg, float("inf")).any()
