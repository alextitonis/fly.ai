"""MavBattery unknown-battery handling (issue #210): SYS_STATUS -> Mission.

#210 asks for the unknown-battery check to be shown working: stop the battery
stream or send `battery_remaining = -1`, and the drone heads home after the
grace period instead of reading the battery as full. The SITL run itself is
still open; this covers the same check at unit level, where the whole chain
(SYS_STATUS -> MavBattery.level() -> Mission.tick()) runs against a fake
MAVLink io on the flight controller's clock, no PX4 needed.

MavBattery is the one hardware class with no test coverage until now: the
mission tests script a FakeBattery that returns None directly, so nothing
proved that PX4's -1, or a stopped SYS_STATUS stream, actually becomes that
None. A regression here (e.g. -1 read as a level, or the stale check lost)
would leave the drone patrolling on an unknowable pack.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path



_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

try:
    import pymavlink  # noqa: F401
except ImportError:  # mav_backend imports pymavlink; stub it like test_drone_light stubs cv2
    _pm = types.ModuleType("pymavlink")
    _mu = types.ModuleType("pymavlink.mavutil")
    _mu.mavlink = types.SimpleNamespace(MAV_MODE_FLAG_SAFETY_ARMED=128)
    _pm.mavutil = _mu
    sys.modules["pymavlink"] = _pm
    sys.modules["pymavlink.mavutil"] = _mu

from drone_fakes import make_mission, state_sequence  # noqa: E402

from autonomy.mav_backend import MavBattery  # noqa: E402
from autonomy.mission import MissionConfig  # noqa: E402
from autonomy.patrol import Lawnmower  # noqa: E402


class _SysStatus:
    def __init__(self, battery_remaining: int):
        self.battery_remaining = battery_remaining


class _FakeIo:
    """The slice of MavLinkIO that MavBattery reads: last message per type,
    the flight controller's clock (boot_ms), and when each type last arrived."""

    def __init__(self):
        self.last: dict[str, object] = {}
        self.boot_ms = 0
        self.seen_ms: dict[str, int] = {}

    def send_sys_status(self, battery_remaining: int, at_ms: int) -> None:
        self.boot_ms = max(self.boot_ms, at_ms)
        self.last["SYS_STATUS"] = _SysStatus(battery_remaining)
        self.seen_ms["SYS_STATUS"] = self.boot_ms

    def advance_clock(self, to_ms: int) -> None:
        """Other messages keep arriving (LOCAL_POSITION_NED at 50 Hz) and move
        the FC clock on, while SYS_STATUS stays silent."""
        self.boot_ms = max(self.boot_ms, to_ms)


class _FakeVehicle:
    def __init__(self, io: _FakeIo):
        self.io = io
        self.parked = False


def _battery() -> tuple[MavBattery, _FakeIo]:
    io = _FakeIo()
    return MavBattery(_FakeVehicle(io)), io


def test_level_is_unknown_before_first_sys_status() -> None:
    bat, _ = _battery()
    assert bat.level() is None


def test_level_reads_fresh_sys_status() -> None:
    bat, io = _battery()
    io.send_sys_status(80, at_ms=1000)
    assert bat.level() == 0.8
    io.send_sys_status(0, at_ms=1500)
    assert bat.level() == 0.0
    io.send_sys_status(100, at_ms=2000)
    assert bat.level() == 1.0


def test_px4_minus_one_is_unknown_not_full() -> None:
    # PX4 sends battery_remaining = -1 when it cannot estimate the pack.
    bat, io = _battery()
    io.send_sys_status(90, at_ms=1000)
    assert bat.level() == 0.9
    io.send_sys_status(-1, at_ms=1500)
    assert bat.level() is None


def test_stopped_stream_goes_stale() -> None:
    # SYS_STATUS streams at 2 Hz; STALE_MS of silence and the level is unknown,
    # even though the last reading itself was a healthy in-range value.
    bat, io = _battery()
    io.send_sys_status(55, at_ms=2000)
    io.advance_clock(2000 + MavBattery.STALE_MS)
    assert bat.level() == 0.55
    io.advance_clock(2000 + MavBattery.STALE_MS + 1)
    assert bat.level() is None


def test_level_recovers_when_stream_resumes() -> None:
    bat, io = _battery()
    io.send_sys_status(-1, at_ms=1000)
    assert bat.level() is None
    io.send_sys_status(42, at_ms=1500)
    assert bat.level() == 0.42


class _MavOnFakeVehicle:
    """MavBattery reads v.io and v.parked; the FC clock follows FakeVehicle time."""

    def __init__(self, vehicle, io: _FakeIo):
        self.vehicle = vehicle
        self.io = io

    @property
    def parked(self) -> bool:
        return self.vehicle.on_ground


def _mission_with_mav_battery(script, grace: float = 5.0):
    """Mission wired to MavBattery over a fake io. `script(t)` returns the
    battery_remaining to stream at 2 Hz, or None to stay silent."""
    m, v, _, _ = make_mission(
        route=Lawnmower(20.0, -4.0, 40.0, 4.0, swath=4.0, loop=True),
        cfg=MissionConfig(height=6.5, battery_unknown_grace=grace),
    )
    io = _FakeIo()
    m.hw.battery = MavBattery(_MavOnFakeVehicle(v, io))
    sent = {"slot": -1}

    def drive(until_t: float, max_ticks: int = 4000) -> bool:
        for _ in range(max_ticks):
            if v.t >= until_t:
                return True
            io.advance_clock(int(v.t * 1000))
            slot = int(v.t * 2)                      # SYS_STATUS at 2 Hz
            if slot != sent["slot"]:
                sent["slot"] = slot
                remaining = script(v.t)
                if remaining is not None:
                    io.send_sys_status(remaining, at_ms=int(v.t * 1000))
            m.tick()
        return v.t >= until_t

    return m, v, drive


def test_mission_returns_home_when_sys_status_stops() -> None:
    # #210, first form: the battery stream stops mid-patrol.
    drop_t, grace = 12.0, 5.0
    m, v, drive = _mission_with_mav_battery(lambda t: 100 if t < drop_t else None, grace)

    assert drive(drop_t)
    assert m.state == "PATROL"

    # The last reading goes stale STALE_MS after the stream stops; the grace
    # period runs from there, so it is still out patrolling before that ends.
    stale_s = MavBattery.STALE_MS / 1000.0
    assert drive(drop_t + stale_s + grace - 0.5)
    assert m.state == "PATROL"

    assert drive(drop_t + stale_s + grace + 2.0)
    assert m.state == "RETURN"
    assert state_sequence(m) == ["CHARGE", "TAKEOFF", "PATROL", "RETURN"]
    assert m.log.returns.get("battery") == 1
    ret_t = m.log.events[-1][0]
    # 2 Hz slots: the last reading can land up to 0.5 s before drop_t
    assert drop_t + stale_s + grace - 0.7 <= ret_t <= drop_t + stale_s + grace + 2.0


def test_mission_returns_home_when_px4_reports_minus_one() -> None:
    # #210, second form: PX4 keeps streaming but reports battery_remaining = -1.
    drop_t, grace = 12.0, 5.0
    m, v, drive = _mission_with_mav_battery(lambda t: 100 if t < drop_t else -1, grace)

    assert drive(drop_t)
    assert m.state == "PATROL"
    assert drive(drop_t + grace - 0.5)
    assert m.state == "PATROL"

    assert drive(drop_t + grace + 2.0)
    assert m.state == "RETURN"
    assert m.log.returns.get("battery") == 1
    ret_t = m.log.events[-1][0]
    assert drop_t + grace - 0.2 <= ret_t <= drop_t + grace + 2.0


def test_brief_minus_one_dropout_rides_out_then_sustained_returns() -> None:
    # A -1 shorter than the grace period must not send it home; a sustained one must.
    grace = 5.0

    def script(t: float):
        if 12.0 <= t < 15.0:
            return -1                                # 3 s dropout: rides out
        if t >= 20.0:
            return -1                                # sustained: heads home
        return 100

    m, v, drive = _mission_with_mav_battery(script, grace)
    assert drive(19.5)
    assert m.state == "PATROL"
    assert drive(20.0 + grace + 2.0)
    assert m.state == "RETURN"
    assert m.log.returns.get("battery") == 1


def test_minus_one_on_the_dock_blocks_takeoff() -> None:
    # Unknown never means charged: -1 from the start, it stays on the dock.
    m, v, drive = _mission_with_mav_battery(lambda t: -1)
    assert drive(10.0)
    assert m.state == "CHARGE"
    assert state_sequence(m) == ["CHARGE"]
    assert len(v.takeoff_calls) == 0
