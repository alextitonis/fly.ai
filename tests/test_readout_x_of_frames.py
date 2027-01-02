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
g = SimpleNamespace(dn_features=lambda counts: counts.shape)
ns = _extract("drone/readout_checks.py", ["x_of"], {"np": np, "g": g})

def test_frames_outside_the_clip_are_refused():
    counts = np.zeros((2, 10, 3))
    assert ns["x_of"](counts) == (2, 10, 3)
    assert ns["x_of"](counts, 5) == (2, 5, 3)
    for bad in (0, -1, 11):
        with pytest.raises(ValueError):
            ns["x_of"](counts, bad)
