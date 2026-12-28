"""pytest tests/test_eyes_cpu.py -- flybrain.eyes (Eyes.drive, blob_for, FeatureDetectors) on CPU."""
import numpy as np
import pytest

from conftest import DNP01, LC4
from flybrain import Blob, Eyes, FeatureDetectors, blob_for
from flybrain.eyes import BACKGROUND

AZ = np.linspace(-1, 1, 41).astype(np.float32)


def test_static_scene_only_drives_by_luminance():
    eyes = Eyes(AZ)
    first = eyes.drive([Blob(center=-0.5, half_width=0.1, darkness=1.0)])
    again = eyes.drive([Blob(center=-0.5, half_width=0.1, darkness=1.0)])
    assert np.array_equal(first, again)                     # nothing changed: no motion term
    inside = np.abs(AZ + 0.5) <= 0.1
    assert np.allclose(again[inside], 0.0)                  # black blob: no light
    assert np.allclose(again[~inside], 0.45 * BACKGROUND)


def test_motion_drives_only_where_the_scene_changed():
    eyes = Eyes(AZ)
    eyes.drive([Blob(center=-0.5, half_width=0.1, darkness=1.0)])
    moved = eyes.drive([Blob(center=0.5, half_width=0.1, darkness=1.0)])
    old, new = np.abs(AZ + 0.5) <= 0.1, np.abs(AZ - 0.5) <= 0.1
    rest = ~(old | new)
    assert (moved[old] > 0.9).all()                         # it got brighter there: strong transient
    assert (moved[new] > 0.9).all()                         # and darker here
    assert np.allclose(moved[rest], 0.45 * BACKGROUND)
    assert moved.min() >= 0.0 and moved.max() <= 1.0


def test_faint_blob_is_weaker_than_dark_blob():
    lum = {}
    for d in (0.2, 1.0):
        eyes = Eyes(AZ)
        eyes.drive([])
        lum[d] = eyes.drive([Blob(0.0, 0.1, d)])[20]
    assert lum[1.0] > lum[0.2] > 0.45 * BACKGROUND


def test_blob_for_side_size_and_clipping():
    left, right = blob_for(-50, 20, 1.0), blob_for(50, 20, 1.0)
    assert left.center < 0 < right.center and left.center == -right.center
    near, far = blob_for(20, 20, 1.0), blob_for(100, 20, 1.0)
    assert near.half_width > far.half_width                 # closer looks bigger
    assert blob_for(1000, 20, 1.0).center == 1.0            # off-screen clips to the edge
    assert blob_for(0, 1, 1.0).half_width >= 0.03
    assert blob_for(1, 1000, 1.0).half_width <= 0.7


def test_feature_detectors_drive_the_side_the_opponent_is_on(make_brain):
    brain = make_brain(noise=False)
    fd = FeatureDetectors(brain)
    assert set(fd.cells["threat"]["L"]) == set(LC4["L"])
    inject = fd.inject(opp=(-30.0, 20.0), threat=1.0)
    driven = {int(i) for idx, _ in inject for i in idx}
    assert set(LC4["L"]) <= driven and not set(LC4["R"]) & driven
    fired = [set(brain.step(inject=fd.inject(opp=(-30.0, 20.0), threat=1.0)).tolist()) for _ in range(4)]
    assert any(DNP01["L"] in f for f in fired) and not any(DNP01["R"] in f for f in fired)


def test_feature_detectors_reject_unknown_parameters(make_brain):
    with pytest.raises(ValueError):
        FeatureDetectors(make_brain(), loom_gainz=1.0)


def test_feature_detectors_threat_respects_cap(make_brain):
    fd = FeatureDetectors(make_brain(), cap=0.2)
    amounts = [float(a) for _, a in fd.inject(opp=(10.0, 10.0), threat=1.0)]
    assert amounts and max(amounts) <= 0.2 + 1e-6
    assert fd.last["threatR"] == pytest.approx(0.2)
def test_feature_detectors_do_not_loom_when_passing_target_crosses_midline(make_brain):
    # A projectile or jumping opponent passing from right (+20) to left (-10) is now receding
    # on the left and never appeared on the left eye before; subtracting the right eye's old
    # smaller angle (22/20 = 1.10) from the left eye's new angle (22/10 = 2.20) used to drive
    # shotL / loomL at full 0.8 V cap and fire a false left-side escape burst.
    brain = make_brain(noise=False)
    fd = FeatureDetectors(brain)

    # Projectile moving left past the fly: dx = +20 (right) -> dx = -10 (left, receding)
    fd.inject(shots=[("p1", 20.0, 22.0)])
    assert fd.last["shotR"] == 0.0 and fd.last["shotL"] == 0.0
    fd.inject(shots=[("p1", -10.0, 22.0)])
    assert fd.last["shotL"] == 0.0 and fd.last["shotR"] == 0.0

    # If a boomerang projectile stays on the left and approaches (-20 -> -10), shotL drives normally.
    fd.inject(shots=[("p1", -20.0, 22.0)])
    assert fd.last["shotL"] == 0.0
    fd.inject(shots=[("p1", -10.0, 22.0)])
    assert fd.last["shotL"] == pytest.approx(0.8)

    # Opponent jumping over the fly (+24 -> -12): chaseL turns to follow, but loomL does not false-fire.
    fd2 = FeatureDetectors(brain)
    fd2.inject(opp=(24.0, 30.0))
    fd2.inject(opp=(-12.0, 30.0))
    assert fd2.last["loomL"] == 0.0
    assert fd2.last["chaseL"] > 0.6


def test_feature_detectors_encoder_arrays_drive_each_fly_differently(make_brain):
    # Encoder parameters may be one value per fly (batched brain, several
    # encoders side by side): the amounts handed to brain.step must stay
    # per-fly, not collapse to a mean or to the first fly's value. Only the
    # display summary `last` is a mean over flies.
    brain = make_brain(noise=False, batch=2)
    fd = FeatureDetectors(brain, threat_max=np.array([0.2, 0.6]),
                          cap=np.array([0.8, 0.5]), chase_base=np.array([0.1, 0.7]))
    inject = fd.inject(opp=(-30.0, 20.0), threat=1.0)
    by_cells = {tuple(idx.tolist()): np.asarray(amount, dtype=float) for idx, amount in inject}
    # threat: threat_max per fly, capped per fly (0.6 -> cap 0.5 on fly 2)
    np.testing.assert_allclose(by_cells[tuple(LC4["L"].tolist())], [0.2, 0.5], atol=1e-6)
    # chase: chase_base + chase_gain * (20/30) per fly, capped per fly;
    # the fixture has no LC10a, so this channel drives no cells here
    np.testing.assert_allclose(by_cells[()], [0.1 + 0.2 * 20 / 30, 0.5], atol=1e-6)
    assert fd.last["threatL"] == pytest.approx(0.35)
    assert fd.last["chaseL"] == pytest.approx((0.1 + 0.2 * 20 / 30 + 0.5) / 2)
    # and the per-fly amounts reach the two flies' voltages separately
    brain.reset(0)
    brain.step(inject=inject)
    np.testing.assert_allclose(brain.v[LC4["L"][0]], [0.14 + 0.2, 0.14 + 0.5], atol=1e-6)
