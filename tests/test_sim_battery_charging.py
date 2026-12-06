"""pytest tests/test_sim_battery_charging.py -q -- drone/autonomy/sim_backend.py: SimBattery charges while
parked far from the dock (issue #223).

land_on_dock() parks the vehicle below 0.6 m anywhere, but SimBattery._update charged whenever parked and
charging() returned parked, while SimDock.docked() additionally requires pad_error < 0.2 m. An emergency
landing 10 m from home at 3% therefore read as recharging and climbed back to full (author's probe: 60 s of
a 120 s charge_time took it to 0.53, charging True). With #221 the mission now parks deliberately away from
the dock in EMERGENCY, so stranded drones would routinely read as recharging.

The fix gates charging on the dock: SimBattery takes the dock and charges only while docked. Parked off the
dock, the level holds (motors off, no charger) instead of draining as if flying.

mujoco/cv2 are stubbed at import: sim_backend only touches them inside functions, and the battery/dock
classes only need the vehicle's t/parked/pad_error/last_cmd.
"""
import sys
import types

import pytest

for _name in ("mujoco", "cv2"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

from drone.autonomy.core import Command
from drone.autonomy.sim_backend import SimBattery, SimDock


class _FakeVehicle:
    """Only what SimBattery/SimDock read: t, parked, pad_error, last_cmd."""

    def __init__(self, t=0.0, parked=False, pad_error=None):
        self._t = t
        self.parked = parked
        self.pad_error = pad_error
        self.last_cmd = Command()

    @property
    def t(self):
        return self._t

    def advance(self, dt):
        self._t += dt


def _battery(parked, pad_error, start=0.03):
    v = _FakeVehicle(parked=parked, pad_error=pad_error)
    return v, SimBattery(v, flight_time=600.0, charge_time=120.0, dock=SimDock(v), start=start)


def test_charges_while_docked():
    v, battery = _battery(parked=True, pad_error=0.05)
    assert battery.charging() is True
    v.advance(60.0)
    assert battery.level() == pytest.approx(0.53)


def test_parked_far_from_dock_does_not_charge():
    # The author's probe: parked, pad_error 10 m, 3%, 60 s of 120 s charge_time -> 0.53 on base.
    v, battery = _battery(parked=True, pad_error=10.0)
    assert battery.charging() is False
    v.advance(60.0)
    assert battery.level() == pytest.approx(0.03)


def test_parked_far_from_dock_holds_instead_of_draining():
    # Motors off, no charger: the level holds, it neither charges nor drains as if flying.
    v, battery = _battery(parked=True, pad_error=10.0, start=0.5)
    v.advance(60.0)
    assert battery.level() == pytest.approx(0.5)


def test_flying_still_drains():
    v, battery = _battery(parked=False, pad_error=None, start=1.0)
    assert battery.charging() is False
    v.advance(60.0)
    assert battery.level() == pytest.approx(1.0 - 60.0 / 600.0)


def test_dock_contacts_boundary():
    v, battery = _battery(parked=True, pad_error=0.19)
    assert battery.charging() is True
    v.pad_error = 0.21
    assert battery.charging() is False
