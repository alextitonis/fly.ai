"""Lander (drone/autonomy/land.py): the last metres onto the pad."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

DRONE = Path(__file__).resolve().parents[1] / "drone"
sys.path.insert(0, str(DRONE))

from autonomy.core import Pose  # noqa: E402
from autonomy.land import Lander  # noqa: E402


def test_a_nonfinite_offset_or_height_hovers_not_flies_or_descends():
    # A NaN pad offset used to become a NaN forward/yaw command, an infinite
    # offset read as full speed ahead, and a centred pad with a NaN height
    # still descended -- all on an unknown position.
    lander = Lander()
    for offset, z in [(np.array([math.nan, 0.0]), 0.1),
                      (np.array([0.0, math.inf]), 0.1),
                      (np.array([0.0, 0.0]), math.nan),
                      (None, 0.1)]:
        fallback = np.array([math.nan, 0.0]) if offset is None else np.array([0.0, 0.0])
        cmd, touch = lander.command(offset, Pose(0.0, 0.0, z, 0.0, 0.0), fallback)
        assert (cmd.forward, cmd.climb, cmd.yaw_rate, cmd.left) == (0.0, 0.0, 0.0, 0.0), (offset, z)
        assert not touch
    # A well-formed centred pad low down still descends and touches down.
    cmd, touch = lander.command(np.array([0.0, 0.0]), Pose(0.0, 0.0, 0.1, 0.0, 0.0),
                                np.array([0.0, 0.0]))
    assert cmd.climb < 0 and touch
