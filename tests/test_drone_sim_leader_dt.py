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
ns = _extract("drone/sim/world.py", ["_segment_gap", "Leader"],
              {"np": np, "ARENA": 2.5, "CRUISE": 1.0, "G": 9.81})

def test_bad_dt_does_not_move_the_leader():
    leader = ns["Leader"](np.random.default_rng(0), [])
    pos, heading = leader.pos.copy(), leader.heading
    for bad in (-0.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            leader.step(bad)
    np.testing.assert_array_equal(leader.pos, pos)
    assert leader.heading == heading
    leader.step(0.02)
    assert np.isfinite(leader.pos).all()
