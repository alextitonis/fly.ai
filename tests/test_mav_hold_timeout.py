"""A stalled PX4 clock must not trap takeoff or landing in a hold."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

# The tests replace setpoint transmission and need no MAVLink connection.
try:
    from autonomy.mav_backend import MavVehicle
except ModuleNotFoundError as exc:
    if exc.name != "pymavlink":
        raise
    with patch.dict(sys.modules, pymavlink=SimpleNamespace(mavutil=None)):
        from autonomy.mav_backend import MavVehicle


@pytest.mark.parametrize("airborne", [False, True], ids=["takeoff", "landing"])
def test_stalled_clock_aborts_hold_before_next_command(airborne):
    io = Mock(boot_ms=1000, armed=airborne)
    io.local.return_value = (0.0, 0.0, 0.4)
    io.height.return_value = 0.4
    # wait_boot already waited its wall timeout. Bound the failing path so a
    # regression cannot hang the test runner along with the mission.
    io.wait_boot.side_effect = [False] * MavVehicle.HOLD_STALLS + [AssertionError("retried with a frozen clock")]
    vehicle = MavVehicle(io)
    vehicle._send = Mock()

    with pytest.raises(TimeoutError):
        if airborne:
            vehicle.land_on_dock()
        else:
            vehicle.take_off(6.5)

    assert vehicle.stalls == MavVehicle.HOLD_STALLS
    assert vehicle.parked == (not airborne)
    io.arm.assert_not_called()
    io.set_mode.assert_not_called()


def test_running_clock_can_finish_a_hold_without_meeting_its_condition():
    io = Mock(boot_ms=1000, armed=False)

    def advance(target_ms):
        io.boot_ms = target_ms
        return True

    io.wait_boot.side_effect = advance
    vehicle = MavVehicle(io)
    assert vehicle._hold(0.06, until=lambda: io.armed) is False
    assert vehicle.target_ms == 1060
    assert vehicle.stalls == 0


def test_a_short_stall_does_not_end_the_hold():
    io = Mock(boot_ms=1000, armed=False)
    calls = iter([False, False])

    def advance(target_ms):
        if next(calls, True):
            io.boot_ms = target_ms
            return True
        return False

    io.wait_boot.side_effect = advance
    vehicle = MavVehicle(io)
    assert vehicle._hold(0.06) is True
    assert vehicle.stalls == 2
