"""stimulate/inject accept empty Python sequences ([] or ()) without IndexError.

np.asarray([]) defaults to float64, so passing an empty list or tuple (e.g. a
filtered neuron list that matched nothing) died in np.add.at with
"arrays used as indices must be of integer (or boolean) type", even though
np.array([], int) and non-empty lists worked.
"""
import numpy as np
import pytest


def test_stimulate_accepts_empty_python_sequences(make_brain):
    brain = make_brain(noise=False, batch=2)
    brain.stimulate([], 0.8)
    brain.stimulate((), [0.5, 0.6])
    assert np.all(brain.v == 0.0)


def test_step_inject_accepts_empty_python_sequences(make_brain):
    brain = make_brain(noise=False, batch=2)
    baseline = make_brain(noise=False, batch=2)
    fired = brain.step(inject=[([], 0.8), ((), [0.5, 0.6])])
    baseline_fired = baseline.step()
    assert [f.tolist() for f in fired] == [f.tolist() for f in baseline_fired]
    assert np.array_equal(brain.v, baseline.v)


def test_non_empty_float_indices_are_still_rejected(make_brain):
    brain = make_brain(noise=False, batch=1)
    with pytest.raises(IndexError):
        brain.stimulate([0.5], 0.8)
