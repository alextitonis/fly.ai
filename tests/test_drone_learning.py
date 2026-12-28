"""Regression tests for drone/learning.py eligibility traces."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def learning(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(DRONE_DIR))
    sys.modules.pop("learning", None)
    mod = importlib.import_module("learning")
    mod.reset()
    return mod


def test_empty_look_does_not_credit_the_previous_looks_cells(learning) -> None:
    learning.value([0], np.array([[1.0, 0.0, 0.0]], np.float32), 3)
    learning.learn([0], [1.0], 3)
    before = learning.of(0, 3)["w"].copy()
    assert before[0] > 0
    # a look where no Kenyon cell fired (e.g. the smell setting silences the visual cells):
    # its punishment belongs to no cells, not to the previous look's
    assert learning.value([0], np.zeros((1, 3), np.float32), 3)[0] == 0
    learning.learn([0], [-1.0], 3)
    assert np.array_equal(learning.of(0, 3)["w"], before)


def test_nonempty_look_still_learns(learning) -> None:
    learning.value([0], np.array([[0.0, 1.0, 0.0]], np.float32), 3)
    learning.learn([0], [1.0], 3)
    w = learning.of(0, 3)["w"]
    assert w[1] > 0 and w[0] == 0 and w[2] == 0
