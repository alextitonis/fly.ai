"""pytest tests/test_team_route_row_none.py -q -- drone/autonomy/team.py: a drone
going home stops claiming its row (team.py docstring, TeamRoute.leave), and
TeamAgent.tick broadcasts "row": None twice a second once it is not in PATROL
-- but TeamRoute.heard only recorded a claim when msg["row"] was not None, so
teammates kept the row claimed until CLAIM_S (8 s) after the last PATROL
broadcast (issue #213).

A "row": None broadcast now drops any claim held by that sender; the CLAIM_S
lapse still covers a silent drone.
"""
import numpy as np

from drone.autonomy.team import TeamRoute


def _route(me=0):
    return TeamRoute(me=me, x0=0, y0=0, x1=40, y1=20, swath=5.0, offset=np.zeros(2))


def test_row_none_clears_senders_claim():
    r = _route()
    r.now = 100.0
    r.heard({"id": 1, "row": 2, "done": []}, 100.0)
    assert r._claimed_by_other(2)
    r.now = 100.5
    r.heard({"id": 1, "row": None, "done": []}, 100.5)
    r.now = 101.0
    assert not r._claimed_by_other(2)


def test_row_none_keeps_other_drones_claim():
    r = _route()
    r.heard({"id": 2, "row": 3, "done": []}, 101.0)
    r.heard({"id": 1, "row": None, "done": []}, 101.5)
    r.now = 102.0
    assert r._claimed_by_other(3)


def test_message_without_row_keeps_claim():
    r = _route()
    r.heard({"id": 2, "row": 3, "done": []}, 101.0)
    r.heard({"id": 2, "done": []}, 102.0)
    r.now = 102.5
    assert r._claimed_by_other(3)


def test_row_none_still_records_done():
    r = _route()
    r.heard({"id": 1, "row": None, "done": [[2, 99.0]]}, 103.0)
    assert r.last_done[2] == 99.0
