"""EnergyPolicy (drone/autonomy/energy.py): when to head home."""
from __future__ import annotations

import math
import sys
from pathlib import Path

DRONE = Path(__file__).resolve().parents[1] / "drone"
sys.path.insert(0, str(DRONE))

from autonomy.energy import EnergyPolicy  # noqa: E402


def test_unknown_charge_or_pose_heads_home_not_stays_out():
    # NaN comparisons are all False, so a NaN battery level, distance home,
    # height or sigma used to read as "plenty of charge, stay on patrol" --
    # and affords_detour read the same NaN as an affordable detour.
    e = EnergyPolicy(flight_time=300.0, cruise=2.0)
    assert not e.must_return(0.9, 10.0, 5.0, 0.5)
    assert e.must_return(0.05, 10.0)
    for args in [(math.nan, 10.0), (math.inf, 10.0), (0.9, math.nan), (0.9, 10.0, math.nan),
                 (0.9, 10.0, 0.0, math.nan), (0.9, -100.0), (0.9, 10.0, -5.0), (0.9, 10.0, 0.0, -1.0)]:
        assert e.must_return(*args), args
    assert e.needed(math.nan) == math.inf
    assert e.needed(10.0) < 0.2
