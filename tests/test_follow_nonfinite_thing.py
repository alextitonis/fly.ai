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
class _Senses:
    def __init__(self, brain):
        self.last = {"loomL": 0.0, "loomR": 0.0, "threatL": 0.0, "threatR": 0.0}
        self.cells = {"loom": {"L": 1, "R": 2}, "threat": {"L": 3, "R": 4}}
    def inject(self, things, wind=None):
        return []
ns = _extract("drone/follow.py", ["FollowSenses"],
              {"np": np, "Senses": _Senses, "Thing": Thing, "CAP": 0.8, "LOOM_GAIN": 10.0,
               "THREAT_NEAR": 1.0, "SMOOTH": 0.12, "NEAR_SIZE": 0.15})

def test_nan_leader_does_not_poison_the_smoothed_size():
    senses = ns["FollowSenses"](None)
    senses.inject([Thing("leader", 0.1, 2.0, 0.2)])
    assert senses.leader_size == 0.2
    senses.inject([Thing("leader", float("nan"), 2.0, float("nan"))])
    assert senses.leader_size is None
    senses.inject([Thing("leader", 0.1, 2.0, 0.3)])
    assert senses.leader_size == 0.3
