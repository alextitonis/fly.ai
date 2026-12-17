"""EnergyPolicy fail-safe: a NaN reading must send the drone home, not keep it out."""
from __future__ import annotations

import math
import sys
from pathlib import Path

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

from autonomy.energy import EnergyPolicy  # noqa: E402

POLICY = EnergyPolicy(flight_time=420.0, cruise=5.0)


def test_normal_needed_is_unchanged() -> None:
    assert POLICY.needed(100.0, height=10.0, sigma=2.0) == 0.10 + (1.4 * 104.0 / 5.0 + 20.0) / 420.0
    assert POLICY.must_return(0.05, 100.0)
    assert not POLICY.must_return(0.95, 100.0)


def test_non_finite_reading_needs_everything() -> None:
    assert POLICY.needed(math.nan) == math.inf
    assert POLICY.needed(100.0, sigma=math.inf) == math.inf
    assert POLICY.must_return(0.95, math.nan)
    assert POLICY.must_return(math.nan, 100.0)


def test_negative_inputs_cannot_shrink_the_reserve() -> None:
    assert POLICY.needed(-1000.0, height=-50.0, sigma=-10.0) == POLICY.reserve


def test_misconfigured_policy_fails_safe() -> None:
    assert EnergyPolicy(flight_time=0.0, cruise=5.0).needed(100.0) == math.inf
    assert EnergyPolicy(flight_time=420.0, cruise=0.0).must_return(0.95, 100.0)
