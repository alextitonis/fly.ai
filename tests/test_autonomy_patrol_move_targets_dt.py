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
ns = _extract("drone/autonomy/sim_backend.py", ["PatrolWorld"],
              {"np": np, "forest": SimpleNamespace(ForestSim=object, HALF=15.0, START=np.zeros(2), EYE_FOVY=90.0),
               "mujoco": object, "pad_texture": lambda: None, "PAD": (1.45, 0.95), "BIG": 0.8, "SMALL": 0.12, "GAP": 0.58})
w = ns["PatrolWorld"].__new__(ns["PatrolWorld"])
w.targets = [{"kind": "animal", "pos": np.array([1.0, 2.0]), "v": np.array([0.3, 0.0])}]
w.target_rng = np.random.default_rng(0)

def test_bad_dt_does_not_poison_targets():
    for bad in (float("nan"), float("inf"), -0.02):
        with pytest.raises(ValueError):
            w.move_targets(bad)
    assert np.isfinite(w.targets[0]["pos"]).all()
    w.move_targets(0.02)
    assert w.targets[0]["pos"][0] > 1.0
