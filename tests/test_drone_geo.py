"""HomeFrame across the antimeridian: longitude differences wrap, they do not span the globe."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.geo import R_EARTH, HomeFrame  # noqa: E402


def test_to_local_wraps_across_antimeridian() -> None:
    # Home just west of the dateline; a fix 0.2 degrees east of it reports lon -179.9.
    frame = HomeFrame(0.0, 179.9)
    x, y, _ = frame.to_local(0.0, -179.9)
    assert x == pytest.approx(np.radians(0.2) * R_EARTH, rel=1e-9)
    assert y == pytest.approx(0.0, abs=1e-9)
    # And the mirror image: home just east, fix just west is 0.2 degrees west.
    x, _, _ = HomeFrame(0.0, -179.9).to_local(0.0, 179.9)
    assert x == pytest.approx(-np.radians(0.2) * R_EARTH, rel=1e-9)


def test_to_latlon_wraps_into_range_and_round_trips() -> None:
    frame = HomeFrame(0.0, 179.9)
    lat, lon, _ = frame.to_latlon(30_000.0, 0.0)
    assert -180.0 <= lon < 180.0
    x, y, _ = frame.to_local(lat, lon)
    assert x == pytest.approx(30_000.0, rel=1e-9)
    assert y == pytest.approx(0.0, abs=1e-6)
