"""Regression test: an unknown reward or look teaches learning.py nothing.

A NaN dopamine turned every weight NaN for good (clip does not remove
NaN), and an infinite Kenyon-cell count left a NaN eligibility trace
that poisoned the weights on the next learn(). learning.py imports
only numpy, so load it straight from drone/.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

_path = Path(__file__).resolve().parent.parent / "drone" / "learning.py"
_spec = importlib.util.spec_from_file_location("drone_learning", _path)
learning = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(learning)

COUNTS = np.array([[3.0, 4.0, 0.0]])


def _learned():
    learning.reset()
    assert learning.value([1], COUNTS, 3)[0] == 0.0
    learning.learn([1], [1.0], 3)
    return learning.of(1, 3)["w"].copy()


def test_unknown_dopamine_teaches_nothing():
    w = _learned()
    for d in (float("nan"), float("inf"), float("-inf")):
        learning.learn([1], [d], 3)
        assert np.array_equal(learning.of(1, 3)["w"], w)
    assert np.isfinite(learning.value([1], COUNTS, 3)).all()


def test_unknown_look_leaves_no_trace():
    w = _learned()
    elig = learning.of(1, 3)["elig"].copy()
    for counts in (np.array([[np.inf, 0.0, 0.0]]), np.array([[np.nan, 0.0, 0.0]])):
        assert learning.value([1], counts, 3)[0] == 0.0
        assert np.array_equal(learning.of(1, 3)["elig"], elig)
    learning.learn([1], [1.0], 3)
    assert np.isfinite(learning.of(1, 3)["w"]).all()
    assert (learning.of(1, 3)["w"] > w).any()


def test_ordinary_learning_unchanged():
    w = _learned()
    assert np.allclose(w, [0.15, 0.2, 0.0])
    assert learning.value([1], COUNTS, 3)[0] > 0.0
    learning.learn([1], [0.0], 3)
    assert np.array_equal(learning.of(1, 3)["w"], w)
