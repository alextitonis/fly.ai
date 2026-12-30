"""A 1-D single sample with a one-label-per-row context uses that expert.

predict() accepts one label per row on the 2-D path, so predict(x, ["winter"])
must not silently fall back to the shared chain where predict(x[None],
["winter"]) and predict(x, "winter") use the winter expert.
"""
import numpy as np
import pytest

from flybrain.sleep import RidgeHeads, Sleeper


def test_1d_predict_with_per_row_context_uses_expert():
    # Same X, opposite y per context: the shared chain fits neither (-1),
    # each expert fits its own context.
    X = np.tile(np.array([[1.0, 0.0]]), (40, 1))
    s = Sleeper(RidgeHeads(1e-4), experts=True, hold_out=0.0)
    s.wake(X, np.full(40, 5.0), "summer")
    s.wake(X, np.full(40, -7.0), "winter")
    s.sleep()

    x = X[0]
    assert float(s.predict(x, context="winter")) == pytest.approx(-7.0)
    assert float(s.predict(x, context=["winter"])) == pytest.approx(-7.0)
    assert float(s.predict(x, context=np.array(["winter"]))) == pytest.approx(-7.0)
    assert float(s.predict(x, context=["summer"])) == pytest.approx(5.0)
    with pytest.raises(ValueError, match="labels for one sample"):
        s.predict(x, context=["winter", "summer"])
