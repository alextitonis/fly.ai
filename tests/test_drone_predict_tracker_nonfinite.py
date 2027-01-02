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

from dataclasses import dataclass
import numpy as np

@dataclass
class Thing:
    kind: str
    bearing: float
    distance: float
    size: float

ns = _extract("drone/predict.py", ["wrap", "Tracker"],
              {"np": np, "Thing": Thing, "MAX_YAW": 3.0, "HOLD_S": 10.0, "FOV_EDGE": 0.7,
               "BEHIND": 2.1, "SCAN": 1.0, "TARGET_MEMORY": 2.0, "SEEN_SMOOTH": 0.25,
               "VEL_SMOOTH": 0.03, "VEL_CAP": 0.6})
Tracker = ns["Tracker"]

def test_zero_dt_and_nan_sighting_do_not_poison():
    tr = Tracker()
    tr.see(Thing("leader", 0.0, 2.0, 0.1), 0.02)
    tr.see(Thing("leader", 0.1, 2.0, 0.1), 0.0)    # same step again
    tr.see(Thing("leader", float("nan"), 2.0, 0.1), 0.02)
    assert np.isfinite(tr.target).all() and np.isfinite(tr.vel).all()
    tr.unseen(0.02)
    guess = tr.guess()
    assert guess is not None and np.isfinite([guess.bearing, guess.distance]).all()
