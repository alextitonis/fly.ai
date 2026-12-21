"""pytest tests/test_drone_learning.py -q -- drone/learning.py key/dopamine pairing."""
import sys
from pathlib import Path

import numpy as np
import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

import learning  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_state():
    learning.reset()
    yield
    learning.reset()


def test_learn_refuses_a_dopamine_count_that_is_not_one_per_fly():
    learning.value([1, 2], np.array([[1.0, 0.0], [0.0, 1.0]]), 2)
    with pytest.raises(ValueError, match="one dopamine value per fly"):
        learning.learn([1, 2], [1.0], 2)
    # refused before any fly learned: both weights are still zero
    assert not learning.STATE[1]["w"].any()
    assert not learning.STATE[2]["w"].any()


def test_value_refuses_a_row_count_that_is_not_one_per_fly():
    with pytest.raises(ValueError, match="one kc_counts row per fly"):
        learning.value([1, 2], np.array([[1.0, 0.0]]), 2)
