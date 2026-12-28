"""TeamRoute claims: a fresh broadcast is the truth about what its sender claims."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from autonomy.team import TeamRoute  # noqa: E402


def _route() -> TeamRoute:
    return TeamRoute(0, 0.0, 0.0, 10.0, 28.0, 5.85, np.zeros(2))


def test_going_home_releases_the_row_at_once():
    route = _route()
    route.heard({"id": 1, "row": 2}, t=100.0)
    route.now = 101.0
    assert route._claimed_by_other(2)
    route.heard({"id": 1, "row": None}, t=101.0)   # peer goes home: row=None twice a second
    assert not route._claimed_by_other(2)


def test_moving_rows_releases_the_old_row():
    route = _route()
    route.heard({"id": 1, "row": 2}, t=100.0)
    route.now = 101.0
    route.heard({"id": 1, "row": 3}, t=101.0)
    assert not route._claimed_by_other(2)
    assert route._claimed_by_other(3)
