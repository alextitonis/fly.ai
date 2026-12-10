import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))

from autonomy.team import TeamRoute


def _route():
    return TeamRoute(me=1, x0=0.0, y0=0.0, x1=10.0, y1=40.0, swath=4.0, offset=[0.0, 0.0])


def test_heard_row_none_clears_prior_claim():
    route = _route()
    route.heard({"id": 2, "row": 3}, 100.0)
    assert route.claims == {3: (2, 100.0)}
    route.heard({"id": 2, "row": None}, 100.5)
    assert route.claims == {}
    route.heard({"id": 2, "row": 4}, 101.0)
    assert route.claims == {4: (2, 101.0)}


def test_heard_move_replaces_prior_claim():
    route = _route()
    route.heard({"id": 2, "row": 3}, 100.0)
    route.heard({"id": 2, "row": 4}, 101.0)
    assert route.claims == {4: (2, 101.0)}


def test_heard_done_only_without_id():
    route = _route()
    route.heard({"id": 2, "row": 3}, 100.0)
    route.heard({"done": [[2, 99.0]]}, 101.0)
    assert route.claims == {3: (2, 100.0)}
    assert route.last_done[2] == 99.0
