"""Regression tests for FeatureDetectors key namespacing, parameter shapes, and sequence azimuths."""
import numpy as np
import pytest

from flybrain.eyes import Blob, Eyes, FeatureDetectors, render


class _StubBrain:
    def __init__(self, batch: int = 2):
        self.batch = batch

    def cells(self, types, side=None):
        base = {"LPLC2": 0, "LC4": 2, "LPLC1": 4, "LC10a": 6}[types[0]]
        return np.array([base + (0 if side == "L" else 1)], dtype=np.int64)


def test_shot_key_opp_does_not_corrupt_opponent_looming_history():
    fd = FeatureDetectors(_StubBrain(batch=1))
    # Frame 1: static opponent at angle 20/40 = 0.5 alongside a smaller shot keyed "opp" (4/40 = 0.1).
    fd.inject(opp=(-40.0, 20.0), shots=[("opp", -40.0, 4.0)])
    assert fd.last["loomL"] == 0.0
    assert fd.last["shotL"] == 0.0

    # Frame 2: opponent has not moved; shot disappeared. Neither loomL nor shotL may false-fire.
    fd.inject(opp=(-40.0, 20.0), shots=())
    assert fd.last["loomL"] == 0.0
    assert fd.last["shotL"] == 0.0

    # Frame 3: newly spawned shot keyed "opp" at larger angle than frame 1's shot does not read opp's angle.
    fd.inject(opp=(-40.0, 20.0), shots=[("opp", -20.0, 4.0)])
    assert fd.last["shotL"] == 0.0


def test_feature_detectors_reject_non_1d_or_mismatched_batch_arrays():
    brain = _StubBrain(batch=2)
    with pytest.raises(ValueError, match="loom_gain"):
        FeatureDetectors(brain, loom_gain=np.array([[10.0], [10.0]], dtype=np.float32))
    with pytest.raises(ValueError, match="cap"):
        FeatureDetectors(brain, cap=np.array([0.5, 0.6, 0.7], dtype=np.float32))

    fd = FeatureDetectors(brain, loom_gain=np.array([5.0, 10.0], dtype=np.float32))
    fd.inject(opp=(-40.0, 20.0))
    inj = dict((int(idx[0]), amt) for idx, amt in fd.inject(opp=(-20.0, 20.0)))
    assert inj[0].shape == (2,)
    np.testing.assert_allclose(inj[0], [0.8, 0.8])


def test_render_and_eyes_accept_python_sequence_azimuths():
    az_list = [-0.5, 0.0, 0.5]
    blobs = [Blob(center=0.0, half_width=0.2, darkness=1.0)]
    np.testing.assert_allclose(render(az_list, blobs), render(np.array(az_list, np.float32), blobs))
    eyes = Eyes(az_list)
    out = eyes.drive(blobs)
    assert out.shape == (3,) and out.dtype == np.float32
