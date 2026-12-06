"""pytest tests/test_pilot_turn_gain.py -q -- drone/pilot.py: BrainSteer wrote its
turn_gain into the shared pilot.TURN_GAIN module global, so constructing a
second BrainSteer silently retuned the first (and any other Pilot in the
process) (issue #216).

Pilot now keeps its gain per instance (the module constant is only the
default); BrainSteer sets the gain on its own FollowPilot instead of writing
the global.
"""
import numpy as np

import drone.pilot as pilot_module
from drone.pilot import GROUPS, Pilot


class _StubBrain:
    """Minimal brain for Pilot: every group present, one neuron each."""

    def __init__(self):
        self.n = 60
        self.groups = {g: np.array([i]) for i, g in enumerate(GROUPS)}

    def cells(self, names, side):
        return np.array([50])


def _steer_left(pilot, steps=25):
    for _ in range(steps):
        pilot.observe(np.array([GROUPS.index("steer_L")]))


def test_two_pilots_keep_their_own_gains():
    a = Pilot(_StubBrain(), turn_gain=1.5)
    b = Pilot(_StubBrain(), turn_gain=0.5)
    _steer_left(a)
    _steer_left(b)
    assert a.command(1.0, 1.0)["yaw_rate"] == 37.5
    assert b.command(1.0, 1.0)["yaw_rate"] == 12.5


def test_retuning_the_module_global_does_not_retune_a_pilot():
    p = Pilot(_StubBrain())
    _steer_left(p)
    before = p.command(1.0, 1.0)["yaw_rate"]
    pilot_module.TURN_GAIN = 2.0
    try:
        assert p.command(1.0, 1.0)["yaw_rate"] == before
    finally:
        pilot_module.TURN_GAIN = 0.5


def test_default_gain_is_the_module_constant():
    p = Pilot(_StubBrain())
    assert p.turn_gain == 0.5
    _steer_left(p)
    assert p.command(1.0, 1.0)["yaw_rate"] == 12.5


def test_follow_pilot_forwards_a_non_default_gain():
    # Review follow-up on #218: BrainSteer builds FollowPilot(self.brain,
    # turn_gain=...) — FollowPilot defines no __init__ of its own, so it
    # inherits Pilot.__init__(brain, turn_gain=None); this proves the
    # keyword actually lands on the instance instead of raising TypeError.
    from drone.follow import FollowPilot

    a = FollowPilot(_StubBrain(), turn_gain=1.5)
    b = FollowPilot(_StubBrain(), turn_gain=0.5)
    _steer_left(a)
    _steer_left(b)
    assert a.turn_gain == 1.5
    assert a.command(1.0, 1.0)["yaw_rate"] == 37.5
    assert b.turn_gain == 0.5
    assert b.command(1.0, 1.0)["yaw_rate"] == 12.5
