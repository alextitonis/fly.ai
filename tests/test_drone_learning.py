"""Tests for drone/learning.py eligibility trace handling."""
import sys
from pathlib import Path

import numpy as np

DRONE_DIR = Path(__file__).resolve().parents[1] / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

import learning  # noqa: E402


def test_blank_look_clears_previous_eligibility_trace():
    learning.reset()
    # First look sets eligibility on cell 0.
    v1 = learning.value([1], np.array([[1.0, 0.0]], dtype=np.float32), n_kc=2)
    assert v1[0] == 0.0
    assert learning.of(1, 2)["elig"] is not None

    # Blank look fires no Kenyon cells: must clear eligibility so dopamine teaches nothing.
    v2 = learning.value([1], np.array([[0.0, 0.0]], dtype=np.float32), n_kc=2)
    assert v2[0] == 0.0
    assert learning.of(1, 2)["elig"] is None

    learning.learn([1], [1.0], n_kc=2)
    assert np.allclose(learning.of(1, 2)["w"], [0.0, 0.0])


def test_active_look_still_learns_from_dopamine():
    learning.reset()
    learning.value([2], np.array([[1.0, 0.0]], dtype=np.float32), n_kc=2)
    learning.learn([2], [1.0], n_kc=2)
    assert np.allclose(learning.of(2, 2)["w"], [learning.LR, 0.0])
