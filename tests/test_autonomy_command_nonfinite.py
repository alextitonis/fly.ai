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
import pytest
ns = _extract("drone/autonomy/core.py", ["Command"], {"np": np})
Command = dataclass(ns["Command"])

def test_nonfinite_command_is_refused():
    for kw in ({"forward": float("nan")}, {"climb": float("inf")}, {"yaw_rate": float("nan")}, {"left": float("-inf")}):
        with pytest.raises(ValueError):
            Command(**kw)
    assert Command(0.5, 0.1, 0.0).as_dict()["forward"] == 0.5
