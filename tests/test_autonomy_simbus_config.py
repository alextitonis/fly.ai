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
ns = _extract("drone/autonomy/team.py", ["SimBus"], {"np": np})

def test_impossible_link_is_refused():
    for kw in ({"loss": float("nan")}, {"reach": float("nan")}, {"delay": -0.5}, {"loss": 1.5},
               {"reach": -1.0}, {"down": (10.0, 5.0)}, {"down": (0.0, float("nan"))}):
        with pytest.raises(ValueError):
            ns["SimBus"](0, **kw)
    bus = ns["SimBus"](0, delay=0.0, loss=0.0, reach=60.0)
    bus.post(1, 0.0, np.zeros(2), {"a": 1})
    assert bus.collect(2, 0.0, np.zeros(2)) == [{"a": 1}]
