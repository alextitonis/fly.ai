"""Regression test: Chooser.pick follows nobody on unknown hue/size/value.

choose.py imports the whole drone stack at module level, so this pulls just
key() and pick() out of the source instead of importing it (as
test_choose_hue_wrap.py does for key()).
"""
from __future__ import annotations

import ast
import math
from pathlib import Path

_source = (Path(__file__).resolve().parent.parent / "drone" / "choose.py").read_text()
_tree = ast.parse(_source)
_fns = [
    node
    for cls in _tree.body if isinstance(cls, ast.ClassDef) and cls.name == "Chooser"
    for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in ("key", "pick")
]
for _fn in _fns:
    _fn.decorator_list = []
_ns: dict = {"math": math, "AVOID": -0.1}
exec(compile(ast.Module(body=_fns, type_ignores=[]), "choose.pick", "exec"), _ns)


class _Chooser:
    key = staticmethod(_ns["key"])

    def __init__(self, value):
        self.value = value

    def pick(self, shapes):
        return _ns["pick"](self, shapes)


def test_unknown_hue_does_not_crash_or_win():
    known = {"hue": 40, "size": 1}
    assert _Chooser({}).pick([{"hue": float("nan"), "size": 10}, known]) is known


def test_unknown_learned_value_follows_nobody():
    assert _Chooser({1: float("nan")}).pick([{"hue": 40, "size": 10}]) is None


def test_unknown_size_does_not_win():
    known = {"hue": 80, "size": 1}
    assert _Chooser({}).pick([{"hue": 40, "size": float("inf")}, known]) is known


def test_ordinary_and_disliked_unchanged():
    liked, disliked = {"hue": 40, "size": 1}, {"hue": 80, "size": 2}
    assert _Chooser({1: 0.5, 2: -0.5}).pick([liked, disliked]) is liked
    assert _Chooser({1: -0.5}).pick([liked]) is None
