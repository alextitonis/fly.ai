"""pytest tests/test_energy_nan.py -q -- drone/autonomy/energy.py: a NaN battery
reading (or NaN uncertainty) must fail safe toward home (issue #182).

Every comparison with NaN is False, so a NaN level reads as "plenty of charge,
stay out": must_return is False at any distance, and the emergency guard in
mission.py (`level() <= cfg.emergency`) is also False, so neither return-home
nor emergency landing ever fires. A NaN sigma likewise defeats both PATROL
exits (needed() is NaN, and the lost check `p.sigma > cfg.max_sigma` is
False). Relatedly, a negative cruise (an unvalidated --speed typo) makes
needed() decrease with distance: needed(100 m) = -0.33.

No SITL or hardware: EnergyPolicy is a pure calculation.
"""
import math

import pytest

from drone.autonomy.energy import EnergyPolicy


def test_low_battery_still_returns():
    # needed(20 m) = 0.197 with the defaults, so 0.15 returns.
    assert EnergyPolicy(240.0, 1.2).must_return(0.15, 20.0)


def test_enough_battery_stays_out():
    assert not EnergyPolicy(240.0, 1.2).must_return(0.9, 20.0)


def test_nan_level_returns():
    # On unpatched code this is False at any distance.
    assert EnergyPolicy(240.0, 1.2).must_return(float("nan"), 20.0)


def test_nan_sigma_returns_even_at_high_battery():
    # On unpatched code this is False: needed() is NaN, and the lost check
    # `p.sigma > cfg.max_sigma` is False too.
    assert EnergyPolicy(240.0, 1.2).must_return(0.9, 20.0, sigma=float("nan"))


def test_nan_distance_returns():
    assert EnergyPolicy(240.0, 1.2).must_return(0.9, float("nan"))


def test_negative_inputs_clamped():
    p = EnergyPolicy(240.0, 1.2)
    assert p.needed(-100.0) == p.needed(0.0)
    assert p.needed(20.0, height=-5.0) == p.needed(20.0)


@pytest.mark.parametrize("flight_time,cruise",
                         [(240.0, 0.0), (240.0, -1.2), (0.0, 1.2), (240.0, float("nan"))])
def test_invalid_construction_rejected(flight_time, cruise):
    # On unpatched code cruise -1.2 constructs fine and needed(100 m) = -0.33.
    with pytest.raises(ValueError):
        EnergyPolicy(flight_time, cruise)
