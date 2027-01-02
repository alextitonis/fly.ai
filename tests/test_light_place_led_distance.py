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
ns = _extract("drone/light.py", ["place_led"],
              {"np": np, "HEIGHT": 6.5, "MIN_LED_HEIGHT": 5.5})
rng = np.random.default_rng(0)

def test_impossible_distance_is_refused():
    for bad in (0.0, -5.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            ns["place_led"](rng, bad)
    az, el, here, led = ns["place_led"](rng, 10.0)
    assert abs(np.linalg.norm(led - here) - 10.0) < 1e-9
