"""Regression test: Chooser.key bins hue on a circle (350 and 10 are the same red bin).

choose.py imports the whole drone stack at module level, so this pulls just the
key() function out of the source instead of importing it.
"""
from __future__ import annotations

import ast
from pathlib import Path

_source = (Path(__file__).resolve().parent.parent / "drone" / "choose.py").read_text()
_tree = ast.parse(_source)
_key_fn = next(
    node
    for cls in _tree.body if isinstance(cls, ast.ClassDef) and cls.name == "Chooser"
    for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "key"
)
_key_fn.decorator_list = []
_ns: dict = {}
exec(compile(ast.Module(body=[_key_fn], type_ignores=[]), "choose.key", "exec"), _ns)
key = _ns["key"]


def test_red_bin_wraps():
    assert key(350) == key(10) == key(0) == 0
    assert key(359) == 0
    assert key(40) == 1
    assert key(320) == 8


def test_bin_boundaries_repeat_every_turn():
    for i in range(9):
        for turn in (-360, 0, 360):
            boundary = 40 * i + 20 + turn
            assert key(boundary - 0.01) == i
            assert key(boundary) == (i + 1) % 9
            assert key(boundary + 0.01) == (i + 1) % 9
