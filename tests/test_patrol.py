import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

import pytest
from autonomy.patrol import Lawnmower


def test_narrower_than_half_a_swath_still_gets_a_middle_row():
    route = Lawnmower(0, 0, 10, 2, swath=10)
    assert route.points, "a 2 m strip with a 10 m swath needs one row, not none"
    assert all(abs(p[1] - 1.0) < 1e-9 for p in route.points)
    assert route.goal() is not None
    assert route.progress == 0.0


def test_non_positive_swath_or_step_is_refused():
    with pytest.raises(ValueError):
        Lawnmower(0, 0, 10, 10, swath=0)
    with pytest.raises(ValueError):
        Lawnmower(0, 0, 10, 10, swath=2, step=-1)
