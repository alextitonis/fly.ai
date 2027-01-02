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
ns = _extract("drone/autonomy/team.py", ["station_clear"], {"np": np, "CLEAR_STATION": 4.0, "PAD_GAP": 2.0})

def test_no_pads_is_the_solo_clearing():
    assert ns["station_clear"]([]) == 4.0
    assert ns["station_clear"]([np.array([0.0, 0.0])]) == 4.0
    assert ns["station_clear"]([np.array([3.0, 4.0])]) == 7.0
