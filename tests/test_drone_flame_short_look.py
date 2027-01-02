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
ns = _extract("drone/flame.py", ["patches"],
              {"np": np, "steady": lambda frames: (_ for _ in ()).throw(AssertionError("steady called")),
               "MIN_PATCH": 60, "COARSE": 0.2, "KEEP": 0.65, "KEEP_LAG": 12, "cv2": None})
patches = ns["patches"]

def test_short_look_is_no_patches():
    assert patches([]) == []
    assert patches([np.zeros((4, 4, 3), np.uint8)]) == []
