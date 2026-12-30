"""Regression tests for beacon.fix_from geometry bounds and non-finite guards."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.beacon import Sighting, fix_from  # noqa: E402
from autonomy.core import Motion  # noqa: E402
from autonomy.localize import FusedLocalizer  # noqa: E402


def test_past_nadir_or_vertical_depression_is_rejected() -> None:
    """Depressions >= pi/2 invert tan(depression) < 0 and must return None instead of a mirrored fix."""
    home = np.array([0.0, 0.0])
    for dep in (np.pi / 2, np.pi / 2 + 0.05, np.radians(120.0), np.pi):
        s = Sighting(bearing=0.0, depression=float(dep), t=1.0)
        assert fix_from(s, x_heading=0.0, z=11.0, home=home, mast=1.0,
                        bearing_sd=0.02, depression_sd=0.01, heading_sd=0.05) is None


def test_nonfinite_inputs_return_none_instead_of_poisoning_localizer() -> None:
    """NaN/Inf sighting fields bypass `< radians(2)` and would poison FusedLocalizer if returned."""
    home = np.array([0.0, 0.0])
    loc = FusedLocalizer(5.0, 0.0, 0.0)
    loc.predict(Motion(v_forward=1.0, v_left=0.0, yaw_rate=0.0, heading=0.0, z=10.0, t=1.0), dt=1.0)

    bad_sightings = [
        Sighting(bearing=float("nan"), depression=0.3, t=1.0),
        Sighting(bearing=0.0, depression=float("nan"), t=1.0),
        Sighting(bearing=0.0, depression=float("inf"), t=1.0),
    ]
    for s in bad_sightings:
        assert fix_from(s, x_heading=0.0, z=10.0, home=home, mast=1.0,
                        bearing_sd=0.02, depression_sd=0.02, heading_sd=0.05) is None

    assert fix_from(Sighting(0.0, 0.3, 1.0), x_heading=float("nan"), z=10.0, home=home, mast=1.0,
                    bearing_sd=0.02, depression_sd=0.02, heading_sd=0.05) is None
    assert fix_from(Sighting(0.0, 0.3, 1.0), x_heading=0.0, z=10.0, home=np.array([float("nan"), 0.0]), mast=1.0,
                    bearing_sd=0.02, depression_sd=0.02, heading_sd=0.05) is None
    assert np.all(np.isfinite(loc.p))


def test_valid_sighting_geometry_and_covariance_unchanged() -> None:
    """Valid acute depressions in [2 deg, 90 deg) still produce exact range and PSD covariance."""
    home = np.array([10.0, -4.0])
    s = Sighting(bearing=0.0, depression=float(np.pi / 4), t=2.0)
    res = fix_from(s, x_heading=0.0, z=11.0, home=home, mast=1.0,
                   bearing_sd=0.02, depression_sd=0.01, heading_sd=0.04)
    assert res is not None
    xy, R = res
    assert np.allclose(xy, np.array([0.0, -4.0]), atol=1e-9)
    eigvals = np.linalg.eigvalsh(R)
    assert np.all(eigvals > 0.0)
