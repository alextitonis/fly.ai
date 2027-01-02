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
ns = _extract("drone/jepa_fit.py", ["eff_rank"], {"np": np})

def test_degenerate_latents_rank_zero():
    assert ns["eff_rank"](np.ones((5, 4))) == 0.0
    assert ns["eff_rank"](np.empty((0, 4))) == 0.0
    with pytest.raises(ValueError):
        ns["eff_rank"](np.array([[float("nan"), 1.0]]))
    assert ns["eff_rank"](np.eye(4)) > 2.0
