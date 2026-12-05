"""A Lawnmower narrower than half its swath still has a route to fly (issue #157).

`np.arange(min + swath/2, max, swath)` is empty when the rectangle's height is
<= swath/2, so the route had no waypoints, `goal()` was None and `progress`
divided by zero. A narrow rectangle gets a single row down its centre instead.
"""
import numpy as np
import pytest

from drone.autonomy.patrol import Lawnmower


def _fly(route, reach=1.0):
    """Walk the whole route from its first waypoint; returns progress samples."""
    seen = []
    here = np.array(route.goal(), dtype=float)
    while route.goal() is not None and len(seen) <= len(route.points):
        seen.append(route.progress)
        route.advance(here, reach)
        if route.goal() is not None:
            here = np.array(route.goal(), dtype=float)
    seen.append(route.progress)
    return seen


def test_narrower_than_half_swath_has_one_centre_row():
    route = Lawnmower(0.0, 0.0, 10.0, 2.0, swath=5.0, loop=False)

    assert len({p[1] for p in route.points}) == 1  # a single row ...
    assert route.points[0][1] == pytest.approx(1.0)  # ... down the centre of y in [0, 2]
    assert route.goal() is not None
    assert route.progress == pytest.approx(0.0)


def test_narrower_than_half_swath_can_be_flown_to_the_end():
    route = Lawnmower(0.0, 0.0, 10.0, 2.0, swath=5.0, loop=False)

    progress = _fly(route)

    assert progress[-1] == pytest.approx(1.0)
    assert all(0.0 <= p <= 1.0 for p in progress)


def test_exactly_half_swath_has_one_centre_row():
    route = Lawnmower(0.0, 0.0, 10.0, 2.5, swath=5.0, loop=False)

    assert len({p[1] for p in route.points}) == 1  # a single row ...
    assert route.points[0][1] == pytest.approx(1.25)  # ... down the centre of y in [0, 2.5]
    assert route.goal() is not None
    assert route.progress == pytest.approx(0.0)


def test_normal_rectangle_rows_unchanged():
    route = Lawnmower(0.0, 0.0, 10.0, 10.0, swath=5.0, loop=False)

    assert len(route.points) == 8
    assert [p[1] for p in route.points] == [2.5] * 4 + [7.5] * 4
    assert route.goal() == pytest.approx(np.array([0.0, 2.5]))
    assert route.progress == pytest.approx(0.0)


def test_zero_height_rectangle_never_divides_by_zero():
    route = Lawnmower(0.0, 0.0, 10.0, 0.0, swath=5.0, loop=False)

    assert route.points == []
    assert route.goal() is None
    assert route.progress == pytest.approx(0.0)
