"""1-D single-sample predict must reshape on every path, not only expert+context.

LightGBMLearner forwards to model.predict, which requires 2-D input; the stub
below enforces the same contract.
"""
import numpy as np

from flybrain.sleep import Sleeper


class TwoDOnly:
    @staticmethod
    def predict(model, X):
        X = np.asarray(X, float)
        if X.ndim != 2:
            raise ValueError("expected 2-D input")
        return X @ model


def test_1d_predict_without_context_and_without_experts():
    w = np.array([1.0, -2.0, 0.5])
    x = np.array([2.0, 1.0, 4.0])
    for experts in (False, True):
        s = Sleeper(TwoDOnly(), model=w, experts=experts)
        assert float(s.predict(x)) == float(x @ w)
        assert float(s.predict(x, context="summer")) == float(x @ w)
    s = Sleeper(TwoDOnly(), model=w, experts=True)
    s.chains[("expert", "summer")] = -w
    assert float(s.predict(x, context="summer")) == float(-(x @ w))
    np.testing.assert_allclose(s.predict(x[None], context="summer"), [-(x @ w)])
