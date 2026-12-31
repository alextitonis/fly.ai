"""A negative component count is not a request for all but the last components."""
import numpy as np
import pytest

from flybrain.reservoir import bases_for


def test_bases_for_refuses_a_negative_component_count():
    X = np.random.default_rng(0).normal(size=(20, 6))
    # vt[:min(-1, rank)] used to slice off only the last component, so k=-1
    # silently built a 5-component basis instead of refusing the count.
    with pytest.raises(ValueError, match="components"):
        bases_for(X, [-1])
    assert bases_for(X, [2])[2][1].shape == (6, 2)
    assert bases_for(X, [0])[0][1].shape == (6, 0)
