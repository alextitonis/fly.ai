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
ns = _extract("drone/jepa_guard.py", ["JepaGuard"],
              {"np": np, "deque": object, "CAMS": (), "SAMPLE_S": 0.2, "CLOSE": 0.8,
               "CMD_SCALE": 1.0, "MODELS": None, "build_model": None, "HISTORY": 3, "AHEAD": 5, "CONE": 0.5})
brain = SimpleNamespace(cells=lambda names: [1], dt=0.02)
import sys
sys.modules.setdefault("torch", SimpleNamespace(load=lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("no checkpoint"))))

def test_impossible_guard_config_is_refused_before_the_model_loads():
    for kw in ({"thr": 1.5}, {"thr": -0.1}, {"thr": float("nan")}, {"volts": 0.0}, {"volts": float("inf")}):
        with pytest.raises(ValueError):
            ns["JepaGuard"](brain, **kw)
