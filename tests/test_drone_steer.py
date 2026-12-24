"""Steering by an unknown pose, goal or height hovers instead of commanding NaN or full speed."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.core import Command, Pose  # noqa: E402
from autonomy.steer import PlainSteer  # noqa: E402


def test_an_unknown_pose_goal_or_height_hovers_not_flies():
    steer = PlainSteer()
    pose = Pose(0.0, 0.0, 6.5, 0.0, 0.0)
    goal = np.array([10.0, 0.0])
    for bad_pose, bad_goal, bad_height in (
        (pose, np.array([math.nan, 0.0]), 6.5),
        (pose, np.array([math.inf, 0.0]), 6.5),
        (pose, goal, math.nan),
        (Pose(0.0, 0.0, math.nan, 0.0, 0.0), goal, 6.5),
        (Pose(0.0, 0.0, 6.5, math.nan, 0.0), goal, 6.5),
        (Pose(math.inf, 0.0, 6.5, 0.0, 0.0), goal, 6.5),
    ):
        assert steer.command(bad_pose, bad_goal, bad_height) == Command()
    assert steer.climb(pose, math.nan) == 0.0
    ahead = steer.command(pose, goal, 6.5)
    assert ahead.forward > 0.0 and ahead.climb == 0.0 and ahead.yaw_rate == 0.0
