"""Regression tests for drone/learning.py silent Kenyon-cell looks."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def learning_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    sys.modules.pop("learning", None)
    mod = importlib.import_module("learning")
    mod.reset()
    yield mod
    mod.reset()


def test_silent_look_clears_stale_eligibility_before_dopamine_arrives(learning_mod):
    n_kc = 6
    a_counts = np.array([[4.0, 3.0, 0.0, 0.0, 0.0, 0.0]], dtype=np.float32)
    silent_counts = np.zeros((1, n_kc), dtype=np.float32)

    # Trial 1: fly sees pattern A and receives +1 reward.
    learning_mod.value([0], a_counts, n_kc)
    learning_mod.learn([0], [1.0], n_kc)
    w_after_a = learning_mod.of(0, n_kc)["w"].copy()
    assert w_after_a[0] > 0.0 and w_after_a[1] > 0.0

    # Trial 2: fly sees a stimulus that leaves 0 Kenyon cells active, followed by -1 punishment.
    val_silent = learning_mod.value([0], silent_counts, n_kc)
    assert val_silent[0] == 0.0
    assert learning_mod.of(0, n_kc)["elig"] is None

    learning_mod.learn([0], [-1.0], n_kc)
    # Punishment on a silent look must not overwrite or reverse pattern A's synapses.
    np.testing.assert_array_equal(learning_mod.of(0, n_kc)["w"], w_after_a)
    assert float(learning_mod.value([0], a_counts, n_kc)[0]) > 0.0


def test_batched_silent_fly_is_isolated_from_active_fly_punishment(learning_mod):
    n_kc = 4
    pattern_a = np.array([[2.0, 0.0, 0.0, 0.0], [2.0, 0.0, 0.0, 0.0]], dtype=np.float32)
    learning_mod.value([10, 11], pattern_a, n_kc)
    learning_mod.learn([10, 11], [1.0, 1.0], n_kc)

    # Next trial (pattern B, punished): fly 10 activates KC 2, fly 11 is silent.
    pattern_b = np.array([[0.0, 0.0, 3.0, 0.0], [0.0, 0.0, 0.0, 0.0]], dtype=np.float32)
    learning_mod.value([10, 11], pattern_b, n_kc)
    learning_mod.learn([10, 11], [-1.0, -1.0], n_kc)

    assert learning_mod.of(10, n_kc)["w"][2] < 0.0
    assert learning_mod.of(11, n_kc)["w"][0] == pytest.approx(learning_mod.LR)
    assert learning_mod.of(11, n_kc)["w"][2] == 0.0


def test_reusing_key_with_new_kc_dimension_reinitializes_cleanly(learning_mod):
    learning_mod.value([7], np.array([[1.0, 2.0, 3.0]], dtype=np.float32), 3)
    learning_mod.learn([7], [1.0], 3)
    out = learning_mod.value([7], np.array([[0.0, 1.0, 0.0, 2.0, 0.0]], dtype=np.float32), 5)
    assert out.shape == (1,) and out[0] == 0.0
    assert learning_mod.of(7, 5)["w"].shape == (5,)
