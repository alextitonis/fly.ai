"""EnergyPolicy: an unknown charge heads home, it does not patrol on."""
from __future__ import annotations

import math
import sys
from pathlib import Path

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.energy import EnergyPolicy  # noqa: E402

POLICY = EnergyPolicy(flight_time=200.0, cruise=2.0)  # needed(100 m) = 0.45


def test_known_charge_uses_the_threshold():
    assert POLICY.must_return(0.4, 100.0)
    assert not POLICY.must_return(0.9, 100.0)


def test_unknown_charge_must_return():
    # NaN compares False against the threshold: without a finite check an
    # invalid battery reading reads as "plenty of charge".
    assert POLICY.must_return(math.nan, 100.0)
    assert POLICY.must_return(math.inf, 100.0)


def test_unknown_distance_must_return():
    assert POLICY.must_return(0.9, math.nan)
