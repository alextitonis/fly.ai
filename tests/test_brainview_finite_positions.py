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
ns = _extract("drone/brainview.py", ["BrainView"],
              {"np": np, "Image": object, "ImageDraw": object,
               "BG": np.zeros(3, np.float32), "DIM": np.ones(3, np.float32), "SPIKE": np.ones(3, np.float32)})
brain = SimpleNamespace(n=3, positions=np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 1.0], [float("inf"), 0.0, 0.5]]))

def test_infinite_position_is_left_out():
    view = ns["BrainView"](brain, {})
    assert view.ok.tolist() == [True, True, False]
    with pytest.raises(ValueError):
        ns["BrainView"](brain, {}, width=40)
