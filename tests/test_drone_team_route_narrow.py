"""A fleet patrol area narrower than half a swath still gets one row.

TeamRoute places its first row half a swath inside the near edge, so an area
no taller than that gets no rows at all: goal() is None and advance() crashes
picking from the empty row list, leaving the strip assigned to no drone.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(_DRONE_DIR))

from autonomy.team import TeamRoute  # noqa: E402


def test_area_narrower_than_half_a_swath_gets_a_centred_row():
    route = TeamRoute(0, 0.0, 0.0, 10.0, 3.0, 8.0, np.zeros(2))
    assert route.rows == [1.5]
    assert route.goal() is not None


def test_area_exactly_half_a_swath_tall_gets_a_centred_row():
    route = TeamRoute(0, 0.0, 2.0, 10.0, 6.0, 8.0, np.zeros(2))
    assert route.rows == [4.0]


def test_narrow_area_route_can_advance_and_finish_its_row():
    route = TeamRoute(0, 0.0, 0.0, 8.0, 3.0, 8.0, np.zeros(2), step=4.0)
    route.advance(np.zeros(2), 1.0)  # picks the only row
    assert route.row == 0
    for point in list(route.points):
        route.advance(point.copy(), 0.5)
    assert route.done_rows == 1


def test_taller_area_keeps_the_original_rows():
    route = TeamRoute(0, 0.0, 0.0, 28.0, 24.0, 8.0, np.zeros(2))
    assert route.rows == [4.0, 12.0, 20.0]
