"""A single sample and a batch of one should select the same expert."""
import numpy as np
import pytest

from flybrain.sleep import RidgeHeads, Sleeper


@pytest.mark.parametrize("context", [["summer"], np.array(["summer"]), np.array("summer")])
def test_single_label_selects_the_expert(context):
    s = Sleeper(RidgeHeads(), experts=True, hold_out=0)
    X = np.zeros((4, 2))
    s.wake(X, [1, 1, 3, 3], ["summer", "summer", "winter", "winter"])
    s.sleep()

    assert s.predict(X[0]) == pytest.approx(2)
    assert s.predict(X[0], context) == pytest.approx(1)
    np.testing.assert_allclose(s.predict(X[:1], context), [1])


def test_single_unseen_label_keeps_shared_multi_output_prediction():
    s = Sleeper(RidgeHeads(), experts=True, hold_out=0)
    X = np.zeros((2, 3))
    s.wake(X, [[1, 2], [3, 4]], ["summer", "winter"])
    s.sleep()

    np.testing.assert_allclose(s.predict(X[0], ["spring"]), [2, 3])
    np.testing.assert_allclose(s.predict(X[0], ["winter"]), [3, 4])
