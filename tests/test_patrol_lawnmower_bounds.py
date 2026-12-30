import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))
from autonomy.patrol import Lawnmower


def test_lawnmower_snaps_row_endpoints_within_rectangle_bounds():
    x1 = 4.0 - 5e-7
    route = Lawnmower(0.0, 0.0, x1, 8.0, swath=4.0, step=4.0)
    xs = [float(p[0]) for p in route.points]
    assert max(xs) <= x1
    assert min(xs) >= 0.0
    assert any(x == x1 for x in xs)

    rev = Lawnmower(x1, 0.0, 0.0, 8.0, swath=4.0, step=4.0)
    rev_xs = [float(p[0]) for p in rev.points]
    assert min(rev_xs) >= 0.0
    assert max(rev_xs) <= x1


def test_lawnmower_rejects_non_positive_or_non_finite_geometry():
    for args in (
        (0.0, 0.0, 10.0, 10.0, 0.0),
        (0.0, 0.0, 10.0, 10.0, -2.0),
        (0.0, 0.0, float("nan"), 10.0, 4.0),
    ):
        with pytest.raises(ValueError):
            Lawnmower(*args)
    with pytest.raises(ValueError):
        Lawnmower(0.0, 0.0, 10.0, 10.0, 4.0, step=0.0)
    with pytest.raises(ValueError):
        Lawnmower(0.0, 0.0, 10.0, 10.0, 4.0, step=-1.0)


def test_advance_ignores_non_finite_position_or_non_positive_reach():
    route = Lawnmower(0.0, 0.0, 4.0, 4.0, swath=4.0, loop=False)
    g0 = route.goal().copy()
    route.advance(np.array([float("nan"), float("nan")]), reach=1.0)
    assert route.i == 0
    route.advance(g0, reach=0.0)
    assert route.i == 0
    route.advance(g0, reach=0.5)
    assert route.i == 1
