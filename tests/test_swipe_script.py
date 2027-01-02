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
ns = _extract("drone/swipe.py", ["script"], {"np": np})

def test_empty_script_is_refused():
    for bad in (0, -2):
        with pytest.raises(ValueError):
            ns["script"](bad, 1)
    out = ns["script"](2, 1)
    assert out.count("swipe left") == 2 and out.count("swipe right") == 2 and out.count("still") == 4
