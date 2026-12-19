"""ColourEyes.shapes(): red at hue 350 and hue 10 is one colour, not two shapes.

Chooser.key already wraps its nine 40-degree hue bins onto the circle
(test_choose_hue_wrap.py); the binning inside shapes() did not, so one red
leader seen as two pieces either side of hue 0 came back as two shapes and
the chooser spent its looks cycling over the same colour twice.

eyes.py imports the MuJoCo simulator stack at module level, so this pulls
the eye classes out of the source with stubs for the simulator names
instead of importing the module, like test_choose_hue_wrap.py does.
"""
from __future__ import annotations

import ast
import colorsys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

_source = (Path(__file__).resolve().parent.parent / "drone" / "eyes.py").read_text()
_tree = ast.parse(_source)
_keep = []
for _node in _tree.body:
    if isinstance(_node, ast.Assign):
        _keep.append(_node)
    elif isinstance(_node, ast.FunctionDef) and _node.name in {"blobs", "hue_of", "merged", "_wrap", "use_cameras"}:
        _keep.append(_node)
    elif isinstance(_node, ast.ClassDef) and _node.name in {"PixelEyes", "ColourEyes"}:
        _keep.append(_node)


class _Thing:
    def __init__(self, kind, bearing, distance, size):
        self.kind, self.bearing, self.distance, self.size = kind, bearing, distance, size


_ns = {"np": np, "Thing": _Thing, "PILLAR_RADIUS": 0.05, "LEADER_RADIUS": 0.1}
exec(compile(ast.Module(body=_keep, type_ignores=[]), "eyes", "exec"), _ns)
CAMERAS = _ns["CAMERAS"]
ColourEyes = _ns["ColourEyes"]


def _picture(blobs):
    img = np.zeros((96, 128, 3), np.uint8)
    for hue, x0 in blobs:
        rgb = tuple(round(c * 255) for c in colorsys.hsv_to_rgb(hue / 360.0, 1.0, 1.0))
        img[40:52, x0:x0 + 12] = rgb
    return img


def _shapes(blobs):
    eyes = ColourEyes(1.0, seed=0)
    pictures = {name: np.zeros((96, 128, 3), np.uint8) for name in CAMERAS}
    pictures["front"] = _picture(blobs)
    _, shapes = eyes.shapes(pictures)
    return shapes


def test_red_either_side_of_zero_is_one_shape():
    shapes = _shapes([(350, 20), (10, 80)])
    assert len(shapes) == 1
    assert min(shapes[0]["hue"], 360 - shapes[0]["hue"]) < 20      # the red, either side of 0


def test_distinct_colours_stay_distinct():
    shapes = _shapes([(350, 20), (130, 80)])
    assert len(shapes) == 2
