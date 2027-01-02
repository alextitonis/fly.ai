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
ns = _extract("drone/choose.py", ["Chooser"],
              {"np": np, "Colours": object, "BLINK_STEPS": 5, "LOOK_STEPS": 25,
               "STICK": 0.6, "AVOID": -0.1, "learning": None})
Chooser = ns["Chooser"]

class _Colours:
    kc = [0, 1]
    quiet = [0]
    cells = [0]
    where = np.array([0, 1])
    class brain:
        v = np.zeros((2, 1))
    def drive(self, hue):
        return np.ones(1)

def test_nonfinite_hue_shape_is_skipped():
    ch = Chooser.__new__(Chooser)
    ch.c, ch.value, ch.i, ch.steps = _Colours(), {}, 0, 0
    ch.counts, ch.current, ch.look, ch.blink = np.zeros(2, np.float32), None, None, 0
    bad = {"hue": float("nan"), "size": 9.0}
    good = {"hue": 150.0, "size": 1.0}
    assert ch.pick([bad, good]) is good
    assert ch.pick([bad]) is None
    ch.before([bad, good])
    assert ch.current is good
