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
ns = _extract("drone/novel.py", ["Memory"], {"np": np, "VALUE_LR": 0.25})
Memory = ns["Memory"]

def test_nonfinite_teach_is_not_stored():
    mem = Memory(1, 3)
    mem.teach(np.array([[3.0, 4.0, 0.0]], np.float32), 1.0)
    fam, val = mem.read(np.array([[3.0, 4.0, 0.0]], np.float32))
    assert fam[0] > 0.99 and val[0] > 0
    mem.teach(np.array([[float("nan"), 0.0, 0.0]], np.float32), 1.0)
    mem.teach(np.array([[0.0, 3.0, 4.0]], np.float32), float("inf"))
    assert len(mem.stored[0]) == 1
    fam, val = mem.read(np.array([[3.0, 4.0, 0.0]], np.float32))
    assert np.isfinite(fam).all() and np.isfinite(val).all() and fam[0] > 0.99
