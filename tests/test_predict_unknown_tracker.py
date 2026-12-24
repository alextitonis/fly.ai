"""An unknown command, sighting or step must not poison the target tracker.

Tracker.move() added the commanded yaw/forward straight into the pose,
see() folded the sighting into the target and its velocity, and unseen()
added dt to the lost clock: one NaN/inf/malformed value in any of them
turned the pose, the predicted target or the give-up clock NaN for good,
so guess() handed LC10a a NaN bearing forever instead of giving up after
HOLD_S. A second sighting at dt=0 did the same to the velocity. An
unknown input now changes nothing it cannot vouch for, and ordinary
tracking is unchanged.
"""
from __future__ import annotations

import importlib.util
import math
import sys
import types
from pathlib import Path

import numpy as np


class Thing:
    def __init__(self, kind, bearing, distance, size=0.1):
        self.kind, self.bearing, self.distance, self.size = kind, bearing, distance, size


# predict.py imports the brain, the eyes and the simulator at module level;
# Tracker needs none of it.
for _name in ("eyes", "events", "flybrain", "flybrain.eyes", "flytalk",
              "follow", "pilot", "sim", "sim.world", "PIL"):
    _stub = types.ModuleType(_name)
    _stub.PixelEyes = _stub.Events = _stub.FlyBrain = object
    _stub.FeatureDetectors = _stub.FollowPilot = _stub.FollowSenses = object
    _stub.DroneSim = object
    _stub.Thing = Thing
    _stub.TURN_GAIN = 1.0
    _stub.BEACONS = {}
    _stub.rewire = lambda *args, **kwargs: None
    _stub.Image = _stub.ImageDraw = _stub.ImageFont = object
    sys.modules.setdefault(_name, _stub)

_spec = importlib.util.spec_from_file_location(
    "predict", Path(__file__).resolve().parents[1] / "drone" / "predict.py"
)
predict = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(predict)

UNKNOWN = (math.nan, math.inf, -math.inf, None, "fast", 10**400)


def _tracked():
    tr = predict.Tracker()
    tr.see(Thing("leader", 0.0, 2.0, 0.1), 0.1)
    tr.see(Thing("leader", 0.1, 1.9, 0.1), 0.1)
    guess = tr.guess()
    assert guess is not None and math.isfinite(guess.bearing) and math.isfinite(guess.distance)
    return tr, guess


def test_unknown_command_or_step_never_moves_the_pose():
    for bad in UNKNOWN:
        tr, before = _tracked()
        pose, heading = tr.pose.copy(), tr.h
        tr.move({"yaw_rate": bad, "forward": 1.0}, 0.1)
        tr.move({"yaw_rate": 1.0, "forward": bad}, 0.1)
        tr.move({"yaw_rate": 1.0, "forward": 1.0}, bad)
        tr.move({"yaw_rate": 1.0, "forward": 1.0}, -0.1)
        assert np.isfinite(tr.pose).all() and math.isfinite(tr.h), (bad, tr.pose, tr.h)
        assert tr.h == heading, (bad, tr.h, heading)
        assert np.allclose(tr.pose, pose), (bad, tr.pose, pose)
        guess = tr.guess()
        assert guess is not None and math.isfinite(guess.bearing), (bad, guess)
    tr, _ = _tracked()
    tr.move({"yaw_rate": 0.5, "forward": 1.0}, 0.2)
    assert abs(tr.h - 0.1) < 1e-9 and tr.pose[0] > 0.19


def test_unknown_sighting_is_no_sighting_and_tracker_survives():
    for bad in UNKNOWN:
        for sighting in (
            Thing("leader", bad, 2.0, 0.1),
            Thing("leader", 0.0, bad, 0.1),
            Thing("leader", 0.0, 2.0, bad),
            Thing("leader", 0.0, -1.0, 0.1),
        ):
            tr, before = _tracked()
            tr.unseen(1.0)
            lost = tr.lost
            tr.see(sighting, 0.1)
            assert tr.lost == lost, (sighting, tr.lost, lost)
            guess = tr.guess()
            assert guess is not None and math.isfinite(guess.bearing) and math.isfinite(guess.distance), (sighting, guess)
            tr.see(Thing("leader", 0.0, 2.0, 0.1), 0.1)
            assert tr.lost == 0.0
            assert math.isfinite(tr.guess().bearing)


def test_zero_or_unknown_step_between_sightings_keeps_velocity_finite():
    for dt in (0.0, -0.1, math.nan, math.inf, None, "now"):
        tr, _ = _tracked()
        tr.see(Thing("leader", 0.5, 1.0, 0.1), dt)
        assert np.isfinite(tr.vel).all() and np.isfinite(tr.target).all(), (dt, tr.vel, tr.target)
        tr.unseen(0.5)
        guess = tr.guess()
        assert guess is not None and math.isfinite(guess.bearing) and math.isfinite(guess.distance), (dt, guess)


def test_unknown_unseen_step_neither_holds_nor_gives_up_early():
    for bad in UNKNOWN + (-1.0,):
        tr, _ = _tracked()
        tr.unseen(bad)
        assert tr.lost == 0.0, (bad, tr.lost)
        assert tr.guess() is not None
    tr, _ = _tracked()
    tr.unseen(predict.HOLD_S + 1.0)
    assert tr.guess() is None


def test_non_dict_command_bool_and_negative_size_change_nothing():
    for cmd in (None, "forward", 1.0, [("forward", 1.0)]):
        tr, before = _tracked()
        tr.move(cmd, 0.1)
        assert tr.guess().bearing == before.bearing and tr.pose.tolist() == [0.0, 0.0], cmd
    for cmd in ({"yaw_rate": True, "forward": 1.0}, {"yaw_rate": 0.0, "forward": False}):
        tr, _ = _tracked()
        tr.move(cmd, 0.1)
        assert tr.pose.tolist() == [0.0, 0.0] and tr.h == 0.0, cmd
    tr, _ = _tracked()
    tr.unseen(1.0)
    tr.see(Thing("leader", 0.0, 2.0, -0.5), 0.1)
    assert tr.lost == 1.0 and tr.size == 0.1 and tr.guess().size == 0.1
    tr.move({"yaw_rate": 0.0, "forward": 1.0}, 0.1)
    assert tr.pose[0] > 0.0
