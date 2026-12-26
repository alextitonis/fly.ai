"""EnergyPolicy: an unknown reading sends the drone home, never keeps it out.

A battery level, distance, height or sigma that is not finite is unknown, the
same as the None `Battery.level()` returns for an unreadable pack. NaN compares
False against everything, so `level <= needed(...)` alone read a NaN pack (or a
NaN way home) as "plenty of charge, stay out" -- and `team.affords_detour`,
which already refuses a None battery, claimed detours on a NaN one.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

DRONE = Path(__file__).resolve().parents[1] / "drone"
sys.path.insert(0, str(DRONE))

from autonomy.energy import EnergyPolicy  # noqa: E402
from autonomy.team import affords_detour  # noqa: E402

ENERGY = EnergyPolicy(flight_time=240.0, cruise=1.2)


def test_ordinary_readings_are_unchanged():
    assert ENERGY.needed(10.0, 6.5) == 0.10 + (1.4 * 10.0 / 1.2 + 6.5 / 0.5) / 240.0
    assert not ENERGY.must_return(0.95, 10.0, 6.5)
    assert ENERGY.must_return(0.15, 10.0, 6.5)


def test_a_non_finite_level_is_an_unknown_pack_not_a_full_one():
    for level in (math.nan, math.inf, -math.inf):
        assert ENERGY.must_return(level, 10.0, 6.5)


def test_a_non_finite_way_home_costs_more_than_any_pack():
    for distance, height, sigma in ((math.nan, 6.5, 0.0), (10.0, math.nan, 0.0),
                                    (10.0, 6.5, math.nan), (math.inf, 6.5, 0.0)):
        assert ENERGY.needed(distance, height, sigma) == math.inf
        assert ENERGY.must_return(0.95, distance, height, sigma)


def test_a_nan_battery_cannot_afford_a_detour():
    here, near, home = np.zeros(2), np.array([5.0, 0.0]), np.zeros(2)
    assert affords_detour(ENERGY, 0.95, here, near, home, height=6.5)
    assert not affords_detour(ENERGY, math.nan, here, near, home, height=6.5)
    assert not affords_detour(ENERGY, None, here, near, home, height=6.5)
