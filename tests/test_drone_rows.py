"""Patrol rows reach both edges of the area (Lawnmower and TeamRoute); the sim's dock-station clearing covers every pad."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.patrol import Lawnmower  # noqa: E402
from autonomy.team import CLEAR_STATION, PAD_GAP, TeamRoute, pad_offsets, station_clear  # noqa: E402

SWATH = 5.85                                            # run_sim / run_team at the default 6.5 m


def _mower_rows(route: Lawnmower) -> list[float]:
    return sorted({float(p[1]) for p in route.points})


def _both(size: float, swath: float) -> list[list[float]]:
    return [_mower_rows(Lawnmower(0.0, 0.0, 10.0, size, swath)), [float(y) for y in TeamRoute(0, 0.0, 0.0, 10.0, size, swath, np.zeros(2)).rows]]


@pytest.mark.parametrize("size", [20.0, 24.0, 26.0, 28.0, 30.0, 32.0, 36.0])
def test_rows_reach_both_edges(size):
    for rows in _both(size, SWATH):
        assert rows[0] - SWATH / 2 <= 1e-9 and rows[-1] + SWATH / 2 >= size - 1e-9
        assert all(0.0 < y < size for y in rows)


def test_default_areas_keep_their_rows():
    # run_sim / run_team: 28 m, swath 5.85; run_px4: 20 m, swath 7.28. No extra row, so recorded runs are unchanged.
    for size, swath in ((28.0, SWATH), (20.0, 2 * 6.5 * np.tan(np.radians(35)) * 0.8)):
        old = list(np.arange(swath / 2, size, swath))
        for rows in _both(size, swath):
            assert len(rows) == len(old) and np.allclose(rows, old)


def test_exact_swath_multiple_adds_no_row():
    assert _both(24.0, 8.0) == [[4.0, 12.0, 20.0]] * 2


def test_sliver_strip_moves_the_last_row_instead_of_duplicating_it():
    # 30 m at swath 5.85: the far-edge strip is 0.75 m, so the old code appended a row 0.75 m from the last one.
    for rows in _both(30.0, SWATH):
        assert np.allclose(rows, [2.925, 8.775, 14.625, 20.475, 27.075])
        assert all(b - a >= SWATH / 4 - 1e-9 for a, b in zip(rows, rows[1:]))
        assert rows[-1] + SWATH / 2 >= 30.0 - 1e-9


def test_narrower_than_half_a_swath_gets_one_centred_row():
    for rows in _both(2.0, SWATH):
        assert np.allclose(rows, [1.0])
    assert Lawnmower(0.0, 0.0, 10.0, 2.0, SWATH).progress == 0.0   # was ZeroDivisionError: no points at all
    TeamRoute(0, 0.0, 0.0, 10.0, 2.0, SWATH, np.zeros(2))._pick(np.zeros(2))  # was ValueError: argmin of empty


@pytest.mark.parametrize("n", range(1, 13))
def test_station_clearing_covers_every_pad(n):
    offsets = pad_offsets(n)
    far = max(float(np.hypot(*o)) for o in offsets)
    assert station_clear(offsets) >= far + PAD_GAP - 1e-9
    if n <= 3:
        assert station_clear(offsets) == CLEAR_STATION     # test 7 flew 3 drones: its forest is unchanged
