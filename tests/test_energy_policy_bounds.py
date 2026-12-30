import math
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))
from autonomy.energy import EnergyPolicy


def test_must_return_fails_safe_on_non_finite_inputs():
    policy = EnergyPolicy(flight_time=300.0, cruise=2.0)
    assert policy.must_return(float("nan"), 10.0, 2.0, 0.5) is True
    assert policy.must_return(0.9, float("nan"), 2.0, 0.5) is True
    assert policy.must_return(0.9, 10.0, float("nan"), 0.5) is True
    assert policy.must_return(0.9, 10.0, 2.0, float("nan")) is True
    assert policy.must_return(0.9, float("inf"), 2.0, 0.5) is True
    assert math.isinf(policy.needed(float("nan"), 1.0, 0.0))


def test_negative_height_and_negative_sigma_do_not_reduce_return_reserve():
    policy = EnergyPolicy(flight_time=200.0, cruise=2.0, reserve=0.10, margin=1.4)
    at_pad = policy.needed(20.0, height=0.0, sigma=0.0)
    below_pad = policy.needed(20.0, height=-2.0, sigma=0.0)
    above_pad = policy.needed(20.0, height=2.0, sigma=0.0)
    assert below_pad == pytest.approx(above_pad)
    assert below_pad > at_pad
    assert policy.needed(0.0, height=0.0, sigma=-5.0) == pytest.approx(0.10)
    assert policy.needed(-10.0, height=0.0, sigma=0.0) == pytest.approx(0.10)


def test_invalid_policy_parameters_rejected():
    for kwargs in (
        {"flight_time": 0.0, "cruise": 2.0},
        {"flight_time": -10.0, "cruise": 2.0},
        {"flight_time": float("nan"), "cruise": 2.0},
        {"flight_time": 300.0, "cruise": 0.0},
        {"flight_time": 300.0, "cruise": -1.0},
        {"flight_time": 300.0, "cruise": 2.0, "reserve": -0.1},
        {"flight_time": 300.0, "cruise": 2.0, "margin": -1.0},
    ):
        with pytest.raises(ValueError):
            EnergyPolicy(**kwargs)
