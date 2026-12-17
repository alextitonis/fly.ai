"""Tests for Lander with an unusable pad position."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.core import Pose  # noqa: E402
from autonomy.land import Lander  # noqa: E402


def test_a_non_finite_pad_offset_is_a_hover_not_a_nan_command() -> None:
    pose = Pose(x=0.0, y=0.0, z=0.5, heading=0.0, t=0.0)
    for offset in (np.array([np.nan, 0.0]), np.array([np.inf, 0.0]), None):
        fallback = np.array([np.nan, np.nan])
        cmd, touchdown = Lander().command(offset, pose, fallback)
        assert (cmd.forward, cmd.climb, cmd.yaw_rate, cmd.left) == (0.0, 0.0, 0.0, 0.0)
        assert not touchdown
