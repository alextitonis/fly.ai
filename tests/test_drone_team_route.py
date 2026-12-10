"""Row placement for the fleet patrol (drone/autonomy/team.py TeamRoute).

A row covers the ground within half a swath either side of it, so the rows
together must reach both edges of the patrol area: a strip beyond the last
row's reach is ground no drone in the fleet is ever assigned.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.team import TeamRoute  # noqa: E402


def test_far_edge_strip_is_covered_when_height_is_not_a_swath_multiple() -> None:
    # run_team.py's default 28 m area with an 8 m swath: rows at 4, 12, 20
    # reach only to y=24, so the strip from y=24 to y=28 is never patrolled.
    route = TeamRoute(0, 0.0, 0.0, 28.0, 28.0, 8.0, np.zeros(2))
    assert route.rows[-1] + 4.0 >= 28.0
    # The added row sits half a swath inside the far edge, like the first row
    # sits half a swath inside the near edge.
    assert route.rows[-1] == 24.0


def test_exact_swath_multiple_keeps_the_original_rows() -> None:
    route = TeamRoute(0, 0.0, 0.0, 28.0, 24.0, 8.0, np.zeros(2))
    assert route.rows == [4.0, 12.0, 20.0]


def test_sub_swath_area_gets_one_midpoint_row() -> None:
    # Height 4 with an 8 m swath: arange(lo + 4, hi, 8) is empty, so without
    # a seeded row the whole area is assigned to no drone.
    route = TeamRoute(0, 0.0, 0.0, 28.0, 4.0, 8.0, np.zeros(2))
    assert route.rows == [2.0]
    # A zero-height area still gets no row.
    assert TeamRoute(0, 0.0, 3.0, 28.0, 3.0, 8.0, np.zeros(2)).rows == []
