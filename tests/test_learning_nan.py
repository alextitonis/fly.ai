"""Regression test: a NaN/inf dopamine must not poison the learned weights."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location(
    "drone_learning", Path(__file__).resolve().parent.parent / "drone" / "learning.py"
)
learning = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(learning)


def test_non_finite_dopamine_leaves_weights_finite():
    learning.reset()
    counts = np.array([[1.0, 0.0]], np.float32)
    learning.value([1], counts, 2)
    learning.learn([1], [float("nan")], 2)
    learning.learn([1], [float("inf")], 2)
    assert np.all(np.isfinite(learning.of(1, 2)["w"]))
    assert np.all(np.isfinite(learning.value([1], counts, 2)))
