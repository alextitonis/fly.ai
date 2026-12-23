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


@pytest.mark.parametrize("n", range(1, 13))
def test_station_clearing_covers_every_pad(n):
    offsets = pad_offsets(n)
    far = max(float(np.hypot(*o)) for o in offsets)
    assert station_clear(offsets) >= far + PAD_GAP - 1e-9
    if n <= 3:
        assert station_clear(offsets) == CLEAR_STATION     # test 7 flew 3 drones: its forest is unchanged


def test_sliver_strip_spreads_rows_instead_of_adding_one():
    # 30 m at 5.85: a 0.75 m strip; spreading 5 rows keeps spacing within 1.125 swath instead of a near-duplicate 6th row (#389)
    for rows in _both(30.0, SWATH):
        assert len(rows) == 5 and abs(rows[0] - SWATH / 2) < 1e-9 and abs(rows[-1] - (30.0 - SWATH / 2)) < 1e-9
        assert max(np.diff(rows)) <= 1.125 * SWATH + 1e-9


def test_area_no_taller_than_half_a_swath_still_gets_one_row():
    # arange(lo + swath/2, hi, swath) is empty once the area is no taller than half a swath:
    # Lawnmower had no points (goal None, progress divided by zero) and TeamRoute.advance()
    # raised on argmin of no rows. One row down the middle sees both edges.
    for size in (2.5, SWATH / 2):
        assert _both(size, SWATH) == [[size / 2]] * 2
        mower = Lawnmower(0.0, 0.0, 10.0, size, SWATH)
        assert mower.goal() is not None and mower.progress == 0.0
        team = TeamRoute(0, 0.0, 0.0, 10.0, size, SWATH, np.zeros(2))
        team.advance(np.zeros(2), 1.0)
        assert team.row == 0 and team.goal() is not None


def test_degenerate_area_or_swath_is_refused_not_a_row():
    # The narrow-area fallback must not turn a zero-height area or a
    # non-positive/NaN swath into a real route flown on repeat.
    import pytest
    for size, swath in ((0.0, SWATH), (10.0, 0.0), (10.0, -SWATH), (10.0, float("nan"))):
        with pytest.raises(ValueError, match="positive height and swath"):
            Lawnmower(0.0, 0.0, 10.0, size, swath)
        with pytest.raises(ValueError, match="positive height and swath"):
            TeamRoute(0, 0.0, 0.0, 10.0, size, swath, np.zeros(2))
    # A narrow area away from y=0 still gets its middle row.
    assert [float(y) for y in TeamRoute(0, 0.0, 5.0, 10.0, 7.5, SWATH, np.zeros(2)).rows] == [6.25]
