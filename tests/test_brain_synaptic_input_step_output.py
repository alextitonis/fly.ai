"""FlyBrain.synaptic_input accepts step()'s per-fly spike lists as well as flat self.fired indices."""
import numpy as np
import pytest

from conftest import A, B, SENS


@pytest.mark.parametrize("deterministic", [False, True])
def test_synaptic_input_accepts_batched_step_output(make_brain, deterministic):
    brain = make_brain(noise=False, batch=2, deterministic=deterministic)
    # Unequal spike counts across flies: fly 0 fires A, fly 1 is silent.
    brain.stimulate([A], [1.5, 0.0])
    fired = brain.step()
    got = brain.synaptic_input(fired)
    want = brain.synaptic_input(brain.fired)
    assert got.shape == (brain.n, 2)
    np.testing.assert_allclose(got, want)
    assert got[B, 0] == pytest.approx(0.5) and got[B, 1] == 0.0
    assert got[SENS, 0] == pytest.approx(0.5) and got[SENS, 1] == 0.0

    # Equal spike counts across flies: [[A], [A]] must not be divmod'd as flat indices.
    brain.reset(0)
    brain.stimulate([A], [1.5, 1.5])
    fired_both = brain.step()
    got_both = brain.synaptic_input(fired_both)
    np.testing.assert_allclose(got_both, brain.synaptic_input(brain.fired))
    assert got_both[B, 0] == pytest.approx(0.5) and got_both[B, 1] == pytest.approx(0.5)


@pytest.mark.parametrize("deterministic", [False, True])
def test_synaptic_input_accepts_empty_python_list(make_brain, deterministic):
    brain = make_brain(noise=False, batch=1, deterministic=deterministic)
    got = brain.synaptic_input([])
    assert got.shape == (brain.n, 1) and not got.any()
