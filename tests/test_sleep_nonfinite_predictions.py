"""A candidate with NaN predictions must not replace a working model."""
import numpy as np
import pytest

from flybrain.sleep import Sleeper


class UnstableLearner:
    def fit(self, X, y, init=None):
        return "candidate"

    def predict(self, model, X):
        return np.where(X[:, 0] < 0, np.nan, 1.0) if model == "candidate" else np.zeros(len(X))

    def size(self, model):
        return 1


@pytest.mark.parametrize("rows", [8, 80])
def test_nan_on_recent_slice_rejects_candidate_even_if_other_blocks_improve(rows):
    s = Sleeper(UnstableLearner(), model="current", hold_out=0)
    X = np.ones((rows, 1))
    X[-1] = -1
    s.wake(X, np.ones(rows))
    report = s.sleep()["chains"]["all"]

    assert not report["accepted"]
    assert s.model == "current"


def test_nan_only_on_old_slice_rejects_candidate():
    s = Sleeper(UnstableLearner(), model="current", hold_out=0)
    s.memory.add([[-1]], [0], "winter", held=[True])
    s.wake(np.ones((8, 1)), np.ones(8), "summer")
    report = s.sleep()["chains"]["all"]

    assert not report["accepted"]
    assert any("winter" in reason for reason in report["why"])
    assert s.model == "current"
