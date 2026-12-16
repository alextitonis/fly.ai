"""A patrol area narrower than half a swath still gets one row down its middle.

The first row sits swath/2 from the near edge, so for an area under half a
swath wide (run_sim --size 2 at the default height, swath 5.85) there was no
row at all: Lawnmower had no goal and its progress divided by the empty
point list, and TeamRoute had no row to pick. One centred row covers such an
area, since the camera sees a full swath across.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.patrol import Lawnmower  # noqa: E402
from autonomy.team import TeamRoute  # noqa: E402

SWATH = 5.85                                            # run_sim / run_team at the default 6.5 m


def test_small_area_gets_one_centred_row():
    for size in (2.0, 2.9):
        route = Lawnmower(0.0, 0.0, size, size, SWATH)
        assert sorted({float(p[1]) for p in route.points}) == [size / 2]
        assert route.goal() is not None
        assert route.progress == 0.0
        team = TeamRoute(0, 0.0, 0.0, size, size, SWATH, np.zeros(2))
        assert [float(y) for y in team.rows] == [size / 2]


def test_small_area_off_origin_and_reversed():
    route = Lawnmower(0.0, 12.0, 10.0, 10.0, SWATH)
    assert sorted({float(p[1]) for p in route.points}) == [11.0]
    team = TeamRoute(0, 0.0, 12.0, 10.0, 10.0, SWATH, np.zeros(2))
    assert [float(y) for y in team.rows] == [11.0]


def test_default_area_rows_unchanged():
    route = Lawnmower(0.0, 0.0, 28.0, 28.0, SWATH)
    assert np.allclose(sorted({float(p[1]) for p in route.points}),
                       list(np.arange(SWATH / 2, 28.0, SWATH)))
