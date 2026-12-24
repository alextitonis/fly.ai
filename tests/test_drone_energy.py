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

def test_a_negative_reserve_or_margin_heads_home_not_stays_out():
    # A negative reserve/margin read as a cheap (even negative) trip home,
    # so a drone on 1% charge stayed out 1000 m from home.
    for policy in [EnergyPolicy(flight_time=300.0, cruise=2.0, reserve=-1.0),
                   EnergyPolicy(flight_time=300.0, cruise=2.0, margin=-10.0),
                   EnergyPolicy(flight_time=300.0, cruise=2.0, reserve=-1.0, margin=-10.0)]:
        assert policy.needed(1000.0) == math.inf
        assert policy.must_return(0.99, 10.0)
    assert not EnergyPolicy(flight_time=300.0, cruise=2.0, reserve=0.0, margin=0.0).must_return(0.99, 10.0)

def test_a_huge_int_or_non_number_heads_home_not_raises():
    # math.isfinite(10**400) raises OverflowError and math.isfinite(None)
    # raises TypeError, so the unknown-input guard itself used to crash
    # instead of heading home.
    e = EnergyPolicy(flight_time=300.0, cruise=2.0)
    assert e.must_return(10**400, 10.0)
    assert e.must_return(0.9, 10**400)
    assert e.must_return(None, 10.0)
    assert e.needed("10") == math.inf
    assert EnergyPolicy(flight_time=10**400, cruise=2.0).needed(10.0) == math.inf
    assert EnergyPolicy(flight_time=300.0, cruise=2.0, reserve=None).must_return(0.99, 10.0)
    assert not e.must_return(0.9, 10.0)
