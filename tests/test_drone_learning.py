"""drone/learning.py: an empty look leaves no eligibility for the next dopamine."""
import importlib.util
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location(
    "drone_learning", Path(__file__).resolve().parent.parent / "drone" / "learning.py")
learning = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(learning)


def test_empty_look_does_not_recredit_the_previous_look():
    learning.reset()
    # A look where cell 0 fired, rewarded: its weight grows.
    learning.value([0], np.array([[1.0, 0.0]], np.float32), 2)
    learning.learn([0], [1.0], 2)
    rewarded = learning.of(0, 2)["w"].copy()
    assert rewarded[0] > 0
    # The next look fires no Kenyon cell at all. Punishing it must not
    # punish the previous look's cells a second time.
    assert learning.value([0], np.zeros((1, 2), np.float32), 2)[0] == 0
    learning.learn([0], [-1.0], 2)
    assert np.array_equal(learning.of(0, 2)["w"], rewarded)
    # A later non-empty look still learns normally.
    learning.value([0], np.array([[0.0, 1.0]], np.float32), 2)
    learning.learn([0], [1.0], 2)
    assert learning.of(0, 2)["w"][1] > 0
