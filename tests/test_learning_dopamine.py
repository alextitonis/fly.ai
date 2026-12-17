"""A non-finite dopamine reading is skipped, not learned into weights that stay NaN for good."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

import learning  # noqa: E402


@pytest.mark.parametrize("dopamine", [math.nan, math.inf, -math.inf])
def test_non_finite_dopamine_does_not_poison_weights(dopamine):
    learning.reset()
    state = learning.of(1, 3)
    state["elig"] = np.array([1.0, 0.0, 0.0], np.float32)
    learning.learn([1], [dopamine], 3)
    assert np.isfinite(state["w"]).all()
    learning.learn([1], [1.0], 3)
    assert state["w"][0] > 0
    assert np.isfinite(learning.value([1], np.array([[1.0, 0.0, 0.0]]), 3)).all()
