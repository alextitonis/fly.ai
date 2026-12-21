"""stimulate/inject accept one neuron index with a per-fly amount.

A scalar idx worked with a scalar amount but died with the documented
per-fly amount ("array is not broadcastable to correct shape"): v[idx] is
(batch,) for a scalar idx, while _amount shapes a per-fly amount (1, batch)
for the (len(idx), batch) block an index array selects.
"""
import numpy as np
import pytest

from conftest import A


def test_stimulate_one_neuron_with_a_per_fly_amount(make_brain):
    brain = make_brain(noise=False, batch=2)
    brain.stimulate(A, [0.5, 0.6])
    assert brain.v[A].tolist() == pytest.approx([0.5, 0.6])


def test_step_inject_one_neuron_with_a_per_fly_amount(make_brain):
    brain = make_brain(noise=False, batch=2)
    brain.step(inject=[(A, [1.5, 0.0])])
    assert set(brain.fired.tolist()) == {A * 2}   # fly 0 only: flat index A * batch + 0
    assert float(brain.v[A, 1]) < 1.0
