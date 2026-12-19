"""MavVehicle._hold must give up when the flight-controller clock stalls.

wait_boot() already reports a stall (link or SITL gone) and tick() counts it
and carries on, but _hold looped on boot_ms alone: with the clock frozen it
waited for an `end` that could never arrive, so take_off() and
land_on_dock() hung for good and took the mission calling them with them.

The fake io below is the slice of MavLinkIO MavVehicle touches, on the flight
controller's clock, no PX4 needed (as in test_mav_battery.py). A frozen clock
is a wait_boot that always reports the stall without boot_ms moving.
"""
from __future__ import annotations

import sys
import threading
import types
from pathlib import Path

import numpy as np
import pytest

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

try:
    import pymavlink  # noqa: F401
except ImportError:  # mav_backend imports pymavlink; stub it like test_mav_battery
    _pm = types.ModuleType("pymavlink")
    _mu = types.ModuleType("pymavlink.mavutil")
    _mu.mavlink = types.SimpleNamespace(
        MAV_MODE_FLAG_SAFETY_ARMED=128,
        MAV_FRAME_LOCAL_NED=1,
        MAV_CMD_COMPONENT_ARM_DISARM=400,
    )
    _pm.mavutil = _mu
    sys.modules["pymavlink"] = _pm
    sys.modules["pymavlink.mavutil"] = _mu

from drone_fakes import DRONE_DIR  # noqa: E402,F401  (puts drone/ on sys.path)

from autonomy.core import Command  # noqa: E402
from autonomy.mav_backend import MavVehicle  # noqa: E402


class _Mav:
    def set_position_target_local_ned_send(self, *args):
        pass


class _Conn:
    target_system, target_component = 1, 1
    mav = _Mav()


class _FakeIo:
    """frozen=True: wait_boot reports a stall and boot_ms never moves."""

    def __init__(self, frozen: bool, height: float = 0.0):
        self.boot_ms = 10_000
        self.frozen = frozen
        self._height = height
        self.c = _Conn()
        self.statustext: list = []
        self._armed = False
        self._mode = (0, 0)
        self.waits = 0

    @property
    def armed(self):
        return self._armed

    @property
    def mode(self):
        return self._mode

    def wait_boot(self, target_ms, wall_timeout=2.0):
        self.waits += 1
        if self.frozen:
            return False
        self.boot_ms = max(self.boot_ms, target_ms)
        return True

    def pump(self, wall_s=0.0):
        pass

    def heading(self):
        return 0.0

    def set_mode(self, main, sub=0):
        pass

    def arm(self, on):
        self._armed = on

    def command(self, *args):
        pass

    def height(self):
        return self._height

    def local(self):
        return np.array([0.0, 0.0, self._height])


def _run(fn, timeout=10.0):
    """Run fn in a thread so a regression hangs the assert, not the suite."""
    box: dict = {}

    def go():
        try:
            box["result"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    thread.join(timeout)
    assert not thread.is_alive(), "did not return: the hold is waiting on a frozen clock"
    return box


def test_hold_gives_up_when_fc_clock_stalls():
    io = _FakeIo(frozen=True)
    vehicle = MavVehicle(io)
    box = _run(lambda: vehicle._hold(1.0, Command()))
    assert box["result"] is False
    assert io.waits == 3
    assert vehicle.stalls == 3


def test_take_off_raises_instead_of_hanging_when_clock_stalls():
    vehicle = MavVehicle(_FakeIo(frozen=True))
    box = _run(lambda: vehicle.take_off(2.0))
    assert isinstance(box.get("error"), RuntimeError)
    assert "PX4 would not arm in OFFBOARD" in str(box["error"])


def test_land_on_dock_returns_when_clock_stalls():
    io = _FakeIo(frozen=True, height=0.5)     # low enough to land, clock dead
    io._armed = True
    vehicle = MavVehicle(io)
    assert not vehicle.parked
    _run(vehicle.land_on_dock)
    assert vehicle.parked                    # the disarm went out; the hold did not hang


def test_hold_unchanged_when_clock_advances():
    io = _FakeIo(frozen=False)
    vehicle = MavVehicle(io)
    assert vehicle._hold(0.1, Command()) is True
    assert io.boot_ms == 10_100

    io2 = _FakeIo(frozen=False)
    vehicle2 = MavVehicle(io2)
    assert vehicle2._hold(5.0, Command(), until=lambda: io2.boot_ms >= 10_060) is True
    assert io2.boot_ms == 10_060


def test_take_off_still_works_when_clock_advances():
    io = _FakeIo(frozen=False)
    vehicle = MavVehicle(io)

    def arm_and_offboard(on):
        io._armed = on
        io._mode = (6, 0) if on else (0, 0)   # PX4_OFFBOARD once armed

    io.arm = arm_and_offboard
    vehicle.take_off(2.0)
    assert not vehicle.parked
    assert vehicle.z_target == pytest.approx(2.0)
