"""Regression tests for drone/choose.py Chooser look identity.

A look takes LOOK_STEPS brain steps, but the shapes list is rebuilt from the
cameras every other tick, so its order and membership change mid-look as
shapes cross between cameras or drop out. The look must stay on the colour it
started on: picking the shape by list position each step switches the drive
to another colour and credits this look's Kenyon-cell spikes to it, so the
fly can end up following the colour it was punished for.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
N_KC = 4
GREEN, PINK = 150.0, 300.0


@pytest.fixture()
def choose_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    stubs = {
        "PIL": {"Image": object, "ImageDraw": object, "ImageFont": object},
        "sim": {"DroneSim": object, "Thing": object},
        "sim.world": {"BEACONS": {}, "SHIRTS": {}},
        "eyes": {"ColourEyes": object, "hue_of": lambda x: 0.0},
        "brainview": {"BrainView": object},
        "follow": {"TURN_GAIN": 1.0, "FollowPilot": object, "FollowSenses": object, "TopMap": object},
        "pilot": {"TURN_GAIN": 1.0},
        "imprint": {"KC_OFFSET": -0.2, "Colours": object},
        "flybrain": {"FlyBrain": object},
    }
    for name, attrs in stubs.items():
        if name not in sys.modules:
            mod = types.ModuleType(name)
            for k, v in attrs.items():
                setattr(mod, k, v)
            monkeypatch.setitem(sys.modules, name, mod)
    for name in ("choose", "learning"):
        sys.modules.pop(name, None)
    return importlib.import_module("choose")


class FakeBrain:
    def __init__(self):
        self.v = np.zeros((8, 1), np.float32)


class FakeColours:
    """KC0 fires under green drive, KC1 under pink; learning weights: green good, pink bad."""

    def __init__(self, learning):
        self.kc = np.arange(N_KC)
        self.brain = FakeBrain()
        self.quiet = np.array([0])
        self.cells = np.array([1, 2])
        self.where = np.arange(8)
        self.driven_hue = None
        learning.reset()
        w = learning.of(0, N_KC)["w"]
        w[0], w[1] = 2.0, -2.0

    def drive(self, hue):
        self.driven_hue = hue
        return np.zeros(len(self.cells), np.float32)

    def fired(self):
        if self.driven_hue is None:
            return np.array([], dtype=int)
        return np.array([0]) if abs(self.driven_hue - GREEN) < 20 else np.array([1])


def shape(hue, bearing, size=1.0):
    return {"hue": hue, "bearing": bearing, "size": size, "n": 10}


A = shape(GREEN, 0.2)
B = shape(PINK, -0.3)


def fresh(choose_mod):
    learning = sys.modules["learning"]
    colours = FakeColours(learning)
    return choose_mod.Chooser(colours), colours


def run_frames(chooser, colours, frames, until_values=1):
    for shapes in frames:
        chooser.before(shapes)
        chooser.after(colours.fired())
        if len(chooser.value) >= until_values:
            return
    raise AssertionError(f"look never completed: value={chooser.value}")


def test_stable_look_credits_the_colour_looked_at(choose_mod) -> None:
    ch, col = fresh(choose_mod)
    run_frames(ch, col, [[A, B]] * 60)
    assert ch.value == {4: pytest.approx(0.482, abs=1e-3)}


def test_list_flip_mid_look_does_not_switch_colours(choose_mod) -> None:
    # B crosses into an earlier-scanned camera at step 20: list order flips mid-look.
    ch, col = fresh(choose_mod)
    frames = [[A, B]] * (choose_mod.BLINK_STEPS + 20) + [[B, A]] * 40
    run_frames(ch, col, frames)
    assert ch.value == {4: pytest.approx(0.482, abs=1e-3)}
    assert ch.pick([A, B]) is A


def test_shape_dropping_out_pauses_the_look(choose_mod) -> None:
    # A is occluded for a while mid-look, then returns: nothing is driven or
    # credited in between, and the finished look is A's alone.
    ch, col = fresh(choose_mod)
    frames = ([[A, B]] * (choose_mod.BLINK_STEPS + 10) + [[B]] * 12 + [[B, A]] * 40)
    run_frames(ch, col, frames)
    assert ch.value == {4: pytest.approx(0.482, abs=1e-3)}


def test_second_look_moves_to_the_next_shape(choose_mod) -> None:
    ch, col = fresh(choose_mod)
    run_frames(ch, col, [[A, B]] * 60)
    run_frames(ch, col, [[A, B]] * 60, until_values=2)
    assert ch.value[8] == pytest.approx(-0.482, abs=1e-3)
    assert ch.pick([A, B]) is A

def test_shape_dropping_out_for_good_abandons_the_look(choose_mod) -> None:
    # A leaves for good mid-look: after a bounded pause the look is abandoned
    # with its partial counts discarded (A is never credited), and the next
    # look latches onto B and credits B alone.
    ch, col = fresh(choose_mod)
    frames = [[A, B]] * (choose_mod.BLINK_STEPS + 10) + [[B]] * 90
    run_frames(ch, col, frames)
    assert 4 not in ch.value
    assert ch.value == {8: pytest.approx(-0.482, abs=1e-3)}


def test_pause_bound_counts_consecutive_absences(choose_mod) -> None:
    # Brief absences separated by returns never add up to an abandonment:
    # the look still completes on A.
    ch, col = fresh(choose_mod)
    frames = [[A, B]] * (choose_mod.BLINK_STEPS + 5)
    for _ in range(3):
        frames += [[B]] * 20 + [[B, A]] * 3
    frames += [[B, A]] * 30
    run_frames(ch, col, frames)
    assert ch.value == {4: pytest.approx(0.482, abs=1e-3)}
