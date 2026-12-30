"""1-D single-sample predict must honour a one-label per-row context.

wake() and batch predict() accept one context label per row, so a single
sample may carry its label as ["summer"] / np.array(["summer"]). The 1-D
path only routed scalar contexts to the expert chain and silently sent
one-label sequences to the shared chain instead.
"""
import numpy as np
import pytest

from flybrain.sleep import Sleeper


class TwoDOnly:
    @staticmethod
    def predict(model, X):
        X = np.asarray(X, float)
        if X.ndim != 2:
            raise ValueError("expected 2-D input")
        return X @ model


def test_1d_predict_one_label_context_routes_to_expert():
    w = np.array([1.0, -2.0, 0.5])
    x = np.array([2.0, 1.0, 4.0])
    s = Sleeper(TwoDOnly(), model=w, experts=True)
    s.chains[("expert", "summer")] = -w
    for context in (["summer"], ("summer",), np.array(["summer"])):
        assert float(s.predict(x, context=context)) == float(-(x @ w))
    # the same label on the batch path already routed to the expert
    np.testing.assert_allclose(s.predict(x[None], context=["summer"]), [-(x @ w)])
    # several labels for one sample are a caller error, not silently ignored
    with pytest.raises(ValueError, match="labels for a single sample"):
        s.predict(x, context=["summer", "winter"])
    # without experts the shared chain still answers
    s2 = Sleeper(TwoDOnly(), model=w, experts=False)
    assert float(s2.predict(x, context=["summer"])) == float(x @ w)
