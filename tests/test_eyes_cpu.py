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


def test_feature_detectors_loom_and_chase_amounts_and_sides():
    # The fixture brain has no LPLC2 (loom) or LC10a (chase) neurons, so the
    # tests above only ever saw empty loom/chase index arrays: loom was only
    # asserted to be 0 and chase only > 0.6. A loom_gain of 0, or loom/chase
    # wired to the wrong side, passed everything. Drive a stub brain whose
    # every channel/side has its own cell and pin the exact amounts.
    ids = {("LPLC2", "L"): 0, ("LPLC2", "R"): 1, ("LC4", "L"): 2, ("LC4", "R"): 3,
           ("LPLC1", "L"): 4, ("LPLC1", "R"): 5, ("LC10a", "L"): 6, ("LC10a", "R"): 7}

    class StubBrain:
        def cells(self, types, side=None):
            return np.array([ids[(t, side)] for t in types])

    fd = FeatureDetectors(StubBrain())
    # Opponent left, angle 20/40 = 0.5, first sighting: no growth, so no loom;
    # chase = 0.6 + 0.2*0.5, threat = 0.8*0.5, all on the left cells only.
    got = {int(idx[0]): float(amount) for idx, amount in fd.inject(opp=(-40.0, 20.0), threat=0.5)}
    assert got == {6: pytest.approx(0.7), 2: pytest.approx(0.4)}
    # Halving the distance doubles the angle to 1.0: growth 0.5 looms at the
    # 0.8 cap on LPLC2-L, and chase 0.6 + 0.2*1.0 reaches the cap too.
    got = {int(idx[0]): float(amount) for idx, amount in fd.inject(opp=(-20.0, 20.0), threat=0.5)}
    assert got == {0: pytest.approx(0.8), 6: pytest.approx(0.8), 2: pytest.approx(0.4)}
    # Crossing to the right at the same angle: chase/threat follow to the
    # right cells and loom does not fire on either side.
    got = {int(idx[0]): float(amount) for idx, amount in fd.inject(opp=(20.0, 20.0), threat=0.5)}
    assert got == {7: pytest.approx(0.8), 3: pytest.approx(0.4)}


def test_feature_detectors_shot_named_opp_does_not_collide_with_opponent(make_brain):
    from flybrain.eyes import FeatureDetectors

    brain = make_brain()
    fd = FeatureDetectors(brain)

    # Frame 1: opponent at dx=40, size=8 (angle 0.2) and a projectile keyed "opp" at dx=40, size=2 (angle 0.05).
    fd.inject(opp=(40.0, 8.0), shots=[("opp", 40.0, 2.0)])
    assert fd.last["shotR"] == 0.0

    # Frame 2: opponent holds steady at (40, 8) -> loomR must be 0.0 (previously seen["opp"] was overwritten
    # with the projectile's 0.05 angle, causing a spurious 1.5 -> 0.8 capped loomR spike on a stationary opponent!).
    # Meanwhile the "opp"-keyed projectile approaches to dx=20, size=2 (angle 0.10 -> growth 0.05 -> shotR 0.5).
    fd.inject(opp=(40.0, 8.0), shots=[("opp", 20.0, 2.0)])
    assert fd.last["loomR"] == 0.0
    assert np.isclose(fd.last["shotR"], 0.5)
