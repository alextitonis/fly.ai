"""State-machine tests for drone/autonomy/mission.py using fake hardware (issue #207).

Runs purely on CPU with no MuJoCo or PX4 installed. Tests every required path
through `Mission.tick()` and verifies the exact state sequence produced.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from drone_fakes import FakeVehicle, make_mission, run_until, state_sequence  # noqa: E402

from autonomy.energy import EnergyPolicy
from autonomy.mission import MissionConfig
from autonomy.patrol import Lawnmower


class _SingleWaypointRoute:
    """Minimal Route with one waypoint at (x, y) that finishes once reached."""

    def __init__(self, x: float, y: float):
        self.pt = np.array([x, y], float)
        self.done = False

    def goal(self) -> np.ndarray | None:
        return None if self.done else self.pt

    def advance(self, here: np.ndarray, reach: float) -> None:
        if not self.done and float(np.hypot(*(here - self.pt))) < reach:
            self.done = True

    @property
    def progress(self) -> float:
        return 1.0 if self.done else 0.0


def test_takeoff_from_dock_reaches_patrol() -> None:
    m, v, _, _ = make_mission(cfg=MissionConfig(height=6.5, first_takeoff=1.0))
    # Stays on dock before first_takeoff
    for _ in range(5):
        m.tick()
    assert m.state == "CHARGE"
    assert len(v.takeoff_calls) == 0

    assert run_until(m, lambda ms: ms.state == "PATROL", max_ticks=500)
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL"]
    assert len(v.takeoff_calls) == 1
    assert v.z > m.cfg.height - 0.5


def test_flat_battery_guard_during_takeoff() -> None:
    # Battery is full on the dock so takeoff begins, then drops to emergency mid-climb.
    def bat_fn(t: float, v: FakeVehicle) -> float:
        return 0.02 if (not v.on_ground and v.z > 2.0) else 1.0

    m, v, _, _ = make_mission(battery_fn=bat_fn, cfg=MissionConfig(height=6.5, emergency=0.03))
    assert run_until(m, lambda ms: ms.state == "DOWN", max_ticks=1000)
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "EMERGENCY", "DOWN"]
    assert m.log.returns.get("emergency") == 1
    assert any(frm == "TAKEOFF" and to == "EMERGENCY" and why == "battery flat" for _, frm, to, why in m.log.events)
    assert v.on_ground


def test_return_on_battery() -> None:
    # Full battery until patrolling, then drops below EnergyPolicy.needed().
    def bat_fn(t: float, v: FakeVehicle) -> float:
        return 0.12 if (not v.on_ground and v.z > 6.0 and t > 10.0) else 1.0

    m, _, _, _ = make_mission(
        battery_fn=bat_fn,
        route=Lawnmower(15.0, -4.0, 30.0, 4.0, swath=4.0, loop=True),
        cfg=MissionConfig(height=6.5),
    )
    assert run_until(m, lambda ms: ms.state == "RETURN", max_ticks=1000)
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN"]
    assert m.log.returns.get("battery") == 1
    assert m.log.events[-1][3] == "battery"


def test_return_on_done() -> None:
    m, _, _, _ = make_mission(
        route=_SingleWaypointRoute(6.0, 0.0),
        cfg=MissionConfig(height=6.5, reach=1.5),
    )
    assert run_until(m, lambda ms: ms.state == "RETURN", max_ticks=1000)
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN"]
    assert m.log.returns.get("done") == 1
    assert m.log.events[-1][3] == "done"


def test_return_on_lost_position() -> None:
    # No GPS -> FusedLocalizer uncertainty sigma grows past cfg.max_sigma during patrol.
    m, _, _, _ = make_mission(
        gps_enabled=False,
        route=Lawnmower(20.0, -4.0, 40.0, 4.0, swath=4.0, loop=True),
        cfg=MissionConfig(height=6.5, max_sigma=3.0),
    )
    assert run_until(m, lambda ms: ms.state == "RETURN", max_ticks=2000)
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN"]
    assert m.log.returns.get("lost") == 1
    assert m.pose.sigma > m.cfg.max_sigma


def test_pad_in_view_land_dock_charge_and_takeoff_again() -> None:
    # Honest 100 s flight-time drain (0.01/s) forces a battery return with enough reserve
    # to reach home, land on the pad, recharge to resume_at, and take off again.
    m, _, _, _ = make_mission(
        initial_battery=0.98,
        drain_per_s=0.01,
        charge_per_s=0.10,
        route=Lawnmower(12.0, -4.0, 24.0, 4.0, swath=4.0, loop=True),
        energy=EnergyPolicy(flight_time=100.0, cruise=2.0, reserve=0.25, margin=1.4, resume_at=0.95),
        cfg=MissionConfig(height=6.5),
    )
    assert run_until(m, lambda ms: ms.log.charges >= 1 and ms.state == "PATROL", max_ticks=5000)
    assert state_sequence(m) == [
        "CHARGE", "TAKEOFF", "PATROL", "RETURN", "LAND", "CHARGE", "TAKEOFF", "PATROL",
    ]
    assert m.log.charges == 1


def test_pad_out_of_view_climb_expanding_square_and_give_up() -> None:
    # Return on done, pad never visible -> climbs to search_height, runs expanding square,
    # then gives up near the battery reserve and descends to DOWN.
    def bat_fn(t: float, v: FakeVehicle) -> float:
        if t < 25.0:
            return 0.98
        # Steady drain during pad search so it climbs to 12 m, searches, then hits give-up threshold.
        return max(0.05, 0.50 - 0.015 * (t - 25.0))

    m, v, _, _ = make_mission(
        battery_fn=bat_fn,
        pad_in_view=False,
        route=_SingleWaypointRoute(5.0, 0.0),
        energy=EnergyPolicy(flight_time=200.0, cruise=2.0, reserve=0.10, margin=1.4, resume_at=0.95),
        cfg=MissionConfig(height=6.5, search_height=12.0, give_up=0.0, emergency=0.03),
    )
    max_z = 0.0
    for _ in range(4000):
        m.tick()
        max_z = max(max_z, v.z)
        if m.state == "DOWN":
            break

    assert m.state == "DOWN"
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN", "LAND", "EMERGENCY", "DOWN"]
    assert max_z >= m.cfg.search_height - 0.5
    assert m.log.search_s > 0.0
    assert m.log.returns.get("gave_up") == 1
    assert any(frm == "LAND" and to == "EMERGENCY" and why == "pad not found" for _, frm, to, why in m.log.events)


def test_missed_pad_retakeoff_and_land_again() -> None:
    # First touchdown misses the dock contacts; mission re-takes off to 1.5 m and lands again.
    m, v, _, _ = make_mission(
        miss_first_n=1,
        route=_SingleWaypointRoute(5.0, 0.0),
        cfg=MissionConfig(height=6.5),
    )
    assert run_until(m, lambda ms: ms.log.charges == 1, max_ticks=4000)
    assert state_sequence(m) == [
        "CHARGE", "TAKEOFF", "PATROL", "RETURN", "LAND", "LAND", "CHARGE",
    ]
    assert m.log.landings_missed == 1
    assert m.log.charges == 1
    assert any(frm == "LAND" and to == "LAND" and why == "missed pad" for _, frm, to, why in m.log.events)
    # Initial takeoff (1.0 m) + missed-pad re-takeoff (1.5 m)
    assert [h for _, h in v.takeoff_calls[:2]] == [1.0, 1.5]


def test_emergency_landing_away_from_dock() -> None:
    # Battery drops below cfg.emergency while patrolling well away from home.
    def bat_fn(t: float, v: FakeVehicle) -> float:
        return 0.02 if np.hypot(v.x, v.y) > 8.0 else 1.0

    m, v, _, dock = make_mission(
        battery_fn=bat_fn,
        route=_SingleWaypointRoute(20.0, 0.0),
        cfg=MissionConfig(height=6.5, emergency=0.03),
    )
    assert run_until(m, lambda ms: ms.state == "DOWN", max_ticks=2000)
    # In Mission.tick(), PATROL evaluates must_return() before the emergency check on the
    # same tick, so a sudden drop to <= emergency transitions PATROL -> RETURN -> EMERGENCY -> DOWN.
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN", "EMERGENCY", "DOWN"]
    assert m.log.returns.get("emergency") == 1
    assert not dock.docked()
    assert float(np.hypot(v.x, v.y)) > 5.0
    # Stays in DOWN on subsequent ticks
    for _ in range(10):
        m.tick()
    assert m.state == "DOWN"


def test_battery_unknown_blocks_takeoff_and_returns_after_grace() -> None:
    # Part 1: battery unknown on the dock -> never takes off.
    m_dock, v_dock, _, _ = make_mission(battery_fn=lambda t, v: None)
    for _ in range(100):
        m_dock.tick()
    assert m_dock.state == "CHARGE"
    assert state_sequence(m_dock) == ["CHARGE"]
    assert len(v_dock.takeoff_calls) == 0

    # Part 2: battery becomes unknown during patrol -> rides out <= grace, returns after > grace.
    drop_t = 12.0
    grace = 5.0

    def bat_fn(t: float, v: FakeVehicle) -> float | None:
        return None if t >= drop_t else 1.0

    m, v, _, _ = make_mission(
        battery_fn=bat_fn,
        route=Lawnmower(20.0, -4.0, 40.0, 4.0, swath=4.0, loop=True),
        cfg=MissionConfig(height=6.5, battery_unknown_grace=grace),
    )
    # Reach PATROL before drop_t
    assert run_until(m, lambda ms: v.t >= drop_t, max_ticks=1000)
    assert m.state == "PATROL"

    # Still in PATROL within grace window
    assert run_until(m, lambda ms: v.t >= drop_t + grace - 0.5, max_ticks=500)
    assert m.state == "PATROL"

    # Transitions to RETURN once unknown duration exceeds grace
    assert run_until(m, lambda ms: ms.state == "RETURN", max_ticks=500)
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN"]
    assert m.log.returns.get("battery") == 1
    ret_t = m.log.events[-1][0]
    assert ret_t >= drop_t + grace - 0.1


def test_return_to_land_transition_captures_frame_for_frame_requiring_pad_finder() -> None:
    """On the tick RETURN transitions to LAND with no frame-requiring detectors, pad.find must receive a camera frame."""
    from drone_fakes import FakePadFinder

    class FrameRequiringPadFinder(FakePadFinder):
        needs_frame = True

        def __init__(self, vehicle, home):
            super().__init__(vehicle, home=home, in_view=True)
            self.received_frames: list[object] = []

        def find(self, frame, pose, camera):
            self.received_frames.append(frame)
            if frame is None:
                return None
            return super().find(frame, pose, camera)

    # Enough battery to take off, patrol one close waypoint, return to home, and land on the visible pad,
    # but low enough on arrival over home (6.5 m -> give-up threshold ~0.12) that a bogus frame=None
    # miss on the RETURN -> LAND transition tick immediately triggers EMERGENCY ("pad not found").
    def bat_fn(t: float, v: FakeVehicle) -> float:
        if t < 8.0:
            return 1.0
        return 0.08

    m, v, _, dock = make_mission(
        battery_fn=bat_fn,
        route=_SingleWaypointRoute(4.0, 0.0),
        energy=EnergyPolicy(flight_time=200.0, cruise=2.0, reserve=0.10, margin=1.4, resume_at=0.95),
        cfg=MissionConfig(height=6.5, emergency=0.03, give_up=0.0),
    )
    pad = FrameRequiringPadFinder(v, home=(0.0, 0.0))
    m.pad = pad

    assert run_until(m, lambda ms: ms.log.charges == 1 or ms.state == "DOWN", max_ticks=3000)
    assert pad.received_frames, "pad.find was never called"
    assert pad.received_frames[0] is not None, "RETURN -> LAND transition passed frame=None to pad.find"
    assert m.log.returns.get("gave_up", 0) == 0
    assert m.log.charges == 1
    assert dock.docked()


def test_look_cut_short_by_return_does_not_finish_on_next_flight() -> None:
    # A dock-light look in progress when the battery forces a return is over.
    # Left set, look_from survives docking and the next flight's first _look()
    # counts a beacon fix seen during RETURN/LAND as that look succeeding and
    # pushes the next real look out by look_every.
    def bat_fn(t: float, v: FakeVehicle) -> float:
        return 0.12 if (not v.on_ground and v.z > 6.0 and t > 10.0) else 1.0

    m, v, _, _ = make_mission(
        battery_fn=bat_fn,
        route=Lawnmower(15.0, -4.0, 30.0, 4.0, swath=4.0, loop=True),
        cfg=MissionConfig(height=6.5),
    )
    assert run_until(m, lambda ms: ms.state == "PATROL", max_ticks=1000)

    class _Beacon:
        mast = 0.0

        def read(self):
            return None

    m.hw.beacon = _Beacon()
    m.look_from = v.t
    m.log.looks = 1
    assert run_until(m, lambda ms: ms.state == "RETURN", max_ticks=1000)
    assert m.look_from is None
    assert m.look_next == 0.0
    assert m.log.looks_seen == 0
