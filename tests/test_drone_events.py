"""Cooldown tests for drone/events.py: an unknown time must not defeat the cooldown."""
from __future__ import annotations

import math

from drone.events import Events


def test_keyed_cooldown_drops_repeats_inside_the_window() -> None:
    bus = Events(cooldown=10.0)
    got = []
    bus.on("new_colour", got.append)
    assert bus.emit("new_colour", t=0.0, key="red")
    assert not bus.emit("new_colour", t=1.0, key="red")
    assert bus.emit("new_colour", t=10.0, key="red")
    assert len(got) == 2


def test_an_unknown_time_neither_fires_inside_the_cooldown_nor_poisons_it() -> None:
    bus = Events(cooldown=10.0)
    got = []
    bus.on("new_colour", got.append)
    assert bus.emit("new_colour", t=0.0, key="red")
    for bad in (math.nan, math.inf, -math.inf):
        assert not bus.emit("new_colour", t=bad, key="red")
    # The bad stamps neither fired nor moved the clock: t=1 is still inside
    # the cooldown from t=0, and t=10 still ends it (inf used to mute the
    # key for good, nan used to let t=1 through).
    assert not bus.emit("new_colour", t=1.0, key="red")
    assert bus.emit("new_colour", t=10.0, key="red")
    assert len(got) == 2
    assert bus.counts["new_colour"] == 2
