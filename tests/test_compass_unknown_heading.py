"""An unknown heading must not drive the compass with NaN.

landmark() put DRIVE * exp(...) on every MeTu cell, and run() adds that
straight into brain.v. A NaN/inf/malformed heading made rel NaN, which is
not outside the field, so every cell got NaN drive; a cell whose field
direction is unknown got NaN the same way. No known heading, no drive.
"""
from __future__ import annotations

import importlib.util
import math
import sys
import types
from pathlib import Path

import numpy as np

# compass.py imports the brain at module level; landmark() needs none of it.
for _name in ("flybrain", "flytalk"):
    _stub = types.ModuleType(_name)
    _stub.FlyBrain = object
    _stub.rewire = lambda *args, **kwargs: None
    sys.modules.setdefault(_name, _stub)

_spec = importlib.util.spec_from_file_location(
    "compass", Path(__file__).resolve().parents[1] / "drone" / "compass.py"
)
compass = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compass)

DEG = np.array([-40.0, -10.0, 0.0, 10.0, 40.0])


def test_unknown_heading_drives_nothing():
    for heading in (math.nan, math.inf, -math.inf, None, "north", 10**400):
        drive = compass.landmark(DEG, heading)
        assert np.isfinite(drive).all(), (heading, drive)
        assert (drive == 0).all(), (heading, drive)
    # Ordinary control: facing the landmark drives the centre cell hardest.
    drive = compass.landmark(DEG, 0.0)
    assert drive[2] == compass.DRIVE
    assert drive[1] == drive[3] > drive[0] == drive[4] > 0
    # Facing away is still outside the field, not a drive.
    assert (compass.landmark(DEG, 180.0) == 0).all()


def test_unknown_field_direction_drives_that_cell_not_nan():
    deg = np.array([0.0, math.nan, math.inf, 10.0])
    drive = compass.landmark(deg, 0.0)
    assert np.isfinite(drive).all(), drive
    assert drive[0] == compass.DRIVE
    assert drive[1] == drive[2] == 0
    assert 0 < drive[3] < compass.DRIVE
