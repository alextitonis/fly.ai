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


def test_blank_look_clears_eligibility_so_reward_credits_nothing(learning) -> None:
    learning.value([1], np.array([[1.0, 0.0, 0.0]], np.float32), 3)
    # A look with no Kenyon cells active is the fly's last look: dopamine
    # arriving now must not credit the previous look's cells.
    assert learning.value([1], np.zeros((1, 3), np.float32), 3)[0] == 0
    learning.learn([1], [1.0], 3)
    assert np.allclose(learning.of(1, 3)["w"], 0)


def test_reward_still_credits_the_last_nonblank_look(learning) -> None:
    learning.value([1], np.array([[1.0, 0.0, 0.0]], np.float32), 3)
    learning.learn([1], [1.0], 3)
    assert np.allclose(learning.of(1, 3)["w"], [learning.LR, 0, 0])
