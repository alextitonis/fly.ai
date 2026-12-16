"""Regression test: longitude wraps at the antimeridian in HomeFrame."""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "drone_geo", Path(__file__).resolve().parent.parent / "drone" / "autonomy" / "geo.py"
)
geo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(geo)


def test_point_across_antimeridian_is_east_not_40000km_west():
    home = geo.HomeFrame(0.0, 179.9)
    x, y, _ = home.to_local(0.0, -179.9)
    assert abs(x - math.radians(0.2) * geo.R_EARTH) < 1e-6
    assert y == 0.0


def test_to_latlon_wraps_back_across():
    home = geo.HomeFrame(0.0, 179.9)
    lat, lon, _ = home.to_latlon(math.radians(0.2) * geo.R_EARTH, 0.0)
    assert abs(lat) < 1e-9
    assert abs(lon - (-179.9)) < 1e-9
