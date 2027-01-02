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
ns = _extract("drone/autonomy/sim_backend.py", ["SimPadFinder"],
              {"np": np, "PadFinder": object, "PatrolWorld": object, "Camera": object, "_footprint": lambda p, c: 1.0})

def test_impossible_pad_finder_config_is_refused():
    for kw in ({"min_px": 0.0}, {"min_px": -1.0}, {"marker": 0.0}, {"pixels": 0}, {"marker": float("nan")}):
        with pytest.raises(ValueError):
            ns["SimPadFinder"](None, None, 1, **kw)
    assert ns["SimPadFinder"](None, None, 1).min_px == 20.0
