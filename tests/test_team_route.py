"""Tests for drone/autonomy/team.py TeamRoute edge cases."""
import sys
from pathlib import Path

import numpy as np

DRONE_DIR = Path(__file__).resolve().parents[1] / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

from autonomy.team import TeamRoute  # noqa: E402


def test_team_route_empty_rows_does_not_crash_on_advance():
    # Patrol height (1.0) is narrower than half the swath (4.0 / 2 = 2.0) -> no rows.
    route = TeamRoute(me=0, x0=0.0, y0=0.0, x1=10.0, y1=1.0, swath=4.0, offset=np.zeros(2))
    assert route.rows == []
    assert route.goal() is None
    assert route.remaining_length(np.zeros(2)) == 0.0

    route.advance(np.zeros(2), reach=1.0)
    assert route.row is None
    assert route.goal() is None
    assert route.done_rows == 0


def test_team_route_normal_area_picks_and_advances():
    route = TeamRoute(me=0, x0=0.0, y0=0.0, x1=4.0, y1=10.0, swath=4.0, offset=np.zeros(2), step=4.0)
    assert len(route.rows) >= 2
    route.advance(np.zeros(2), reach=1.0)
    assert route.row is not None
    assert route.goal() is not None
