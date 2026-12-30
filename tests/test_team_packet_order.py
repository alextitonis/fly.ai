"""A late position broadcast must not undo a newer separation decision."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.core import Pose  # noqa: E402
from autonomy.team import TeamAgent, TeamRoute  # noqa: E402


@pytest.mark.parametrize("new_x, old_x, must_hold", [(1.0, 5.0, True), (5.0, 1.0, False)])
def test_late_packet_cannot_move_peer_or_reclaim_row(new_x, old_x, must_hold):
    route = TeamRoute(1, 0, 0, 20, 20, 4, np.zeros(2))
    vehicle = SimpleNamespace(t=10.0, holds=0)
    mission = SimpleNamespace(state="PATROL", pose=Pose(0, 0, 6.5, 0, 10),
                              hw=SimpleNamespace(battery=SimpleNamespace(level=lambda: 0.9)))
    peer = {"id": 0, "state": "PATROL", "z": 6.5}
    packets = iter([
        [{**peer, "t": 10.0, "xy": [new_x, 0], "row": 1}],
        [{**peer, "t": 9.0, "xy": [old_x, 0], "row": 0}],
        [{**peer, "t": 10.5, "xy": [old_x, 0], "row": 2}],
    ])
    link = SimpleNamespace(receive=lambda: next(packets), send=lambda msg: None)
    agent = TeamAgent(1, mission, link, route, vehicle, np.zeros(2), None)
    agent.tick()
    assert vehicle.hold == must_hold

    vehicle.t = 10.2
    agent.tick()
    assert vehicle.hold == must_hold
    assert agent.peers[0]["heard"] == 10.0
    assert 0 not in route.claims

    vehicle.t = 10.5
    agent.tick()
    assert vehicle.hold != must_hold
    assert 2 in route.claims
