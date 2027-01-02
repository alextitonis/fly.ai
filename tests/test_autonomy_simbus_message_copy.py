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

import copy
import numpy as np
ns = _extract("drone/autonomy/team.py", ["SimBus"], {"np": np, "copy": copy})

def test_message_is_not_shared():
    bus = ns["SimBus"](0, delay=0.0, loss=0.0, reach=60.0)
    msg = {"rows": [1]}
    bus.post(1, 0.0, np.zeros(2), msg)
    msg["rows"].append(99)
    got2 = bus.collect(2, 0.0, np.zeros(2))
    assert got2 == [{"rows": [1]}]
    got2[0]["rows"].append(7)
    assert bus.collect(3, 0.0, np.zeros(2)) == [{"rows": [1]}]
