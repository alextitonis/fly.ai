"""Lawnmower row placement: every strip of the rectangle is within one swath of a row."""
from __future__ import annotations

import sys
from pathlib import Path

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

from autonomy.patrol import Lawnmower  # noqa: E402


def _rows(route):
    return sorted({float(p[1]) for p in route.points})


def test_far_edge_strip_is_covered_when_height_is_not_a_swath_multiple():
    # 20 m tall, 8 m swath: rows at y=4 and y=12 cover up to y=16 only,
    # so the strip from y=16 to y=20 would never be seen.
    route = Lawnmower(0.0, 0.0, 10.0, 20.0, swath=8.0)
    rows = _rows(route)
    assert rows[-1] + 4.0 >= 20.0
    assert rows[0] - 4.0 <= 0.0


def test_rectangle_narrower_than_half_a_swath_still_gets_a_row():
    route = Lawnmower(0.0, 0.0, 10.0, 3.0, swath=8.0)
    assert route.points
    assert route.goal() is not None
    assert route.progress == 0.0
    assert _rows(route) == [1.5]


def test_exact_swath_multiple_keeps_the_original_rows():
    route = Lawnmower(4.0, -4.0, 12.0, 4.0, swath=4.0, loop=False, step=4.0)
    assert _rows(route) == [-2.0, 2.0]
