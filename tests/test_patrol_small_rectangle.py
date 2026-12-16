"""Regression test: a rectangle no taller than half a swath still gets a row."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location(
    "drone_patrol", Path(__file__).resolve().parent.parent / "drone" / "autonomy" / "patrol.py"
)
patrol = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(patrol)


def test_small_rectangle_has_waypoints_and_progress():
    route = patrol.Lawnmower(0.0, 0.0, 20.0, 4.0, swath=10.0)
    assert route.points
    assert all(abs(p[1] - 2.0) < 1e-9 for p in route.points)
    assert route.goal() is not None
    assert route.progress == 0.0


def test_normal_rectangle_unchanged():
    route = patrol.Lawnmower(0.0, 0.0, 20.0, 25.0, swath=10.0)
    assert sorted({round(float(p[1]), 6) for p in route.points}) == [5.0, 15.0, 20.0]
