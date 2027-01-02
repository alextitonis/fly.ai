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
class _PixelEyes:
    pass
flame = SimpleNamespace(KEEP=0.5, patches=lambda frames: frames)
ns = _extract("drone/forest.py", ["FireEyes"],
              {"np": np, "PixelEyes": _PixelEyes, "flame": flame, "Thing": tuple,
               "_wrap": lambda a: float((a + np.pi) % (2 * np.pi) - np.pi),
               "MIN_HOT": 60, "TRACK_MIN": 12, "FIRE_WIDTH": 1.0, "TARGET_SIZE": 0.2})

def test_patch_outside_the_picture_is_skipped():
    eyes = object.__new__(ns["FireEyes"])
    eyes.column = np.linspace(0.7, -0.7, 128)
    eyes.rad_per_px = 0.01
    patches = [{"x": -1, "n": 999, "flame": True, "keep": 0.0},
               {"x": 500, "n": 999, "flame": True, "keep": 0.0},
               {"x": 64, "n": 10, "flame": True, "keep": 0.0}]
    best, moving = eyes.look({"front": patches}, {"front": 0.0})
    assert best is not None and abs(best - float(eyes.column[64])) < 1e-9
    assert moving == best
