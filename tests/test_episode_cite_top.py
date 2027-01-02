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
ns = _extract("flybook/worker/episode.py", ["Episodes"],
              {"np": np, "FastBrain": object, "FlyBrain": object, "SENSES": {}, "WING_MN": [],
               "DIALS": [], "DIAL_LEVELS": {}, "SENSE_OF": {}, "clean": lambda s: s,
               "WARM_S": 0.5, "STIM_S": 1.0, "AMOUNT": 0.8, "DT": 0.02, "CONFIG": {}})
eps = ns["Episodes"].__new__(ns["Episodes"])
eps.types = np.array(["A", "B", "C"])
eps.type_matrix = np.eye(3, dtype=np.float32)
counts, mean, sd = np.array([10.0, 0.0, 0.0]), np.zeros(3), np.ones(3)

def test_impossible_cite_args_are_refused():
    for kw in ({"top": 0}, {"top": -1}, {"min_z": float("nan")}, {"min_z": -1.0}):
        with pytest.raises(ValueError):
            eps.cite(counts, mean, sd, **kw)
    assert eps.cite(counts, mean, sd, top=1) == [{"type": "A", "z": 10.0}]
