"""Regression tests for paired_runs cell-index validation and wilson non-finite guards."""
from __future__ import annotations

import numpy as np
import pytest

from flybrain.stats import paired_runs, wilson


def test_paired_runs_refuses_negative_and_out_of_range_cell_indices(make_brain):
    brain = make_brain(batch=2)
    steps_before = brain.steps
    with pytest.raises(ValueError, match="out of range"):
        paired_runs(brain, [], [], seeds=[0], steps=9, settle_s=0.2, cells=[-1])
    with pytest.raises(ValueError, match="out of range"):
        paired_runs(brain, [], [], seeds=[0], steps=9, settle_s=0.2, cells=[0, brain.n])
    # Validation must fail before running reset/settle steps on the brain.
    assert brain.steps == steps_before


def test_paired_runs_refuses_non_integer_cell_indices(make_brain):
    brain = make_brain(batch=1)
    with pytest.raises(ValueError, match="integer neuron indices"):
        paired_runs(brain, [], [], seeds=[0], steps=9, settle_s=0.0, cells=[1.9])
    with pytest.raises(ValueError, match="integer neuron indices"):
        paired_runs(brain, [], [], seeds=[0], steps=9, settle_s=0.0, cells=np.array(["0"]))


def test_wilson_refuses_non_finite_inputs():
    with pytest.raises(ValueError, match="finite"):
        wilson(np.nan, 10)
    with pytest.raises(ValueError, match="finite"):
        wilson(1, np.inf)
    with pytest.raises(ValueError, match="finite"):
        wilson(1, 10, z=np.inf)
    with pytest.raises(ValueError, match="finite"):
        wilson(1, 10, z=np.nan)
    with pytest.raises(ValueError, match="finite"):
        wilson(np.array([1.0, np.nan]), np.array([10.0, 10.0]))
