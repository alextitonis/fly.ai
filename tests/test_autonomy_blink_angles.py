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
ns = _extract("drone/autonomy/blink.py", ["ForwardCamera", "angles_to_pixel"], {"np": np, "dataclass": dataclass})

def test_nonfinite_ray_is_none():
    cam = ns["ForwardCamera"]()
    assert ns["angles_to_pixel"](float("nan"), 0.5, cam) is None
    assert ns["angles_to_pixel"](0.0, float("inf"), cam) is None
    u, v = ns["angles_to_pixel"](0.0, cam.pitch, cam)
    assert abs(u - cam.cx) < 1e-6 and abs(v - cam.cy) < 1e-6
