"""Fake-hardware harness for testing drone/autonomy/mission.py without MuJoCo or PX4.

All fakes implement the abstract interfaces in `autonomy.core` and `autonomy.land`
honestly, using a simple kinematic vehicle integrator so tests can script battery
level over time, GPS availability, pad visibility, and dock contact.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

import numpy as np

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

from autonomy.core import (  # noqa: E402
    Battery,
    Camera,
    Command,
    Dock,
    GpsFix,
    GpsSensor,
    Hardware,
    Motion,
    MotionSensor,
    Pose,
    Vehicle,
    wrap,
)
from autonomy.energy import EnergyPolicy  # noqa: E402
from autonomy.land import PadFinder  # noqa: E402
from autonomy.localize import FusedLocalizer  # noqa: E402
from autonomy.mission import Mission, MissionConfig  # noqa: E402
from autonomy.patrol import Lawnmower, Route  # noqa: E402
from autonomy.report import Reporter  # noqa: E402
from autonomy.steer import PlainSteer  # noqa: E402


class FakeVehicle(Vehicle):
    """Kinematic vehicle that integrates Command(forward, climb, yaw_rate) honestly."""

    def __init__(self, period: float = 0.1, x: float = 0.0, y: float = 0.0, z: float = 0.0, heading: float = 0.0):
        self.period = float(period)
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
        self.heading = float(heading)
        self._t = 0.0
        self.last_cmd = Command()
        self.on_ground = True
        self.takeoff_calls: list[tuple[float, float]] = []
        self.land_calls: list[tuple[float, float, float, float]] = []

    @property
    def t(self) -> float:
        return self._t

    def tick(self, cmd: Command) -> None:
        self.last_cmd = cmd
        dt = self.period
        if not self.on_ground:
            self.heading = wrap(self.heading + cmd.yaw_rate * dt)
            self.x += float(np.cos(self.heading) * cmd.forward * dt)
            self.y += float(np.sin(self.heading) * cmd.forward * dt)
            self.z = max(0.0, self.z + cmd.climb * dt)
        self._t = round(self._t + dt, 6)

    def land_on_dock(self) -> None:
        self.z = 0.0
        self.on_ground = True
        self.last_cmd = Command()
        self.land_calls.append((self._t, self.x, self.y, self.z))

    def take_off(self, height: float) -> None:
        self.on_ground = False
        self.z = float(height)
        self.takeoff_calls.append((self._t, float(height)))


class FakeMotionSensor(MotionSensor):
    """Reads body-frame motion directly from FakeVehicle."""

    def __init__(self, vehicle: FakeVehicle):
        self.v = vehicle

    def read(self) -> Motion:
        cmd = Command() if self.v.on_ground else self.v.last_cmd
        return Motion(
            v_forward=cmd.forward,
            v_left=0.0,
            yaw_rate=cmd.yaw_rate,
            heading=self.v.heading,
            z=self.v.z,
            t=self.v.t,
        )


class FakeGpsSensor(GpsSensor):
    """Returns exact (or gated/disabled) GPS fixes from FakeVehicle."""

    def __init__(self, vehicle: FakeVehicle, enabled: bool | Callable[[float, FakeVehicle], bool] = True, accuracy: float = 0.5):
        self.v = vehicle
        self.enabled = enabled
        self.accuracy = float(accuracy)

    def read(self) -> GpsFix | None:
        ok = self.enabled(self.v.t, self.v) if callable(self.enabled) else bool(self.enabled)
        if not ok:
            return None
        return GpsFix(self.v.x, self.v.y, self.v.z, self.accuracy, self.v.t)


class FakeBattery(Battery):
    """Scriptable battery: supports a callable(t, vehicle) -> float | None, or automatic drain/charge."""

    def __init__(
        self,
        vehicle: FakeVehicle,
        dock: FakeDock,
        level_fn: Callable[[float, FakeVehicle], float | None] | None = None,
        initial: float = 1.0,
        drain_per_s: float = 0.002,
        charge_per_s: float = 0.05,
    ):
        self.v = vehicle
        self.dock = dock
        self.level_fn = level_fn
        self._level = float(initial)
        self.drain_per_s = float(drain_per_s)
        self.charge_per_s = float(charge_per_s)
        self._last_t = vehicle.t

    def _advance(self) -> None:
        dt = max(0.0, self.v.t - self._last_t)
        self._last_t = self.v.t
        if dt <= 0.0:
            return
        if self.charging():
            self._level = min(1.0, self._level + self.charge_per_s * dt)
        elif not self.v.on_ground:
            self._level = max(0.0, self._level - self.drain_per_s * dt)

    def level(self) -> float | None:
        if self.level_fn is not None:
            return self.level_fn(self.v.t, self.v)
        self._advance()
        return self._level

    def charging(self) -> bool:
        return self.dock.docked()


class FakeDock(Dock):
    """Dock contact sensor; can script missed landings before a successful dock."""

    def __init__(
        self,
        vehicle: FakeVehicle,
        home: tuple[float, float] = (0.0, 0.0),
        radius: float = 0.5,
        miss_first_n: int = 0,
    ):
        self.v = vehicle
        self.home = np.asarray(home, float)
        self.radius = float(radius)
        self.miss_first_n = int(miss_first_n)
        self._misses_used = 0
        self._last_land_count = 0
        self._miss_land_count = -1

    def docked(self) -> bool:
        if not self.v.on_ground:
            return False
        dist = float(np.hypot(self.v.x - self.home[0], self.v.y - self.home[1]))
        if dist > self.radius:
            return False
        # A scripted miss belongs to that landing, not to the first poll of
        # it: remember which landing missed, so docked()/charging() keep
        # answering False for it however often they are polled.
        land_count = len(self.v.land_calls)
        if land_count > self._last_land_count:
            self._last_land_count = land_count
            if self._misses_used < self.miss_first_n:
                self._misses_used += 1
                self._miss_land_count = land_count
        return land_count != self._miss_land_count


class FakeCamera(Camera):
    """Downward camera returning a minimal RGB frame."""

    def frame(self) -> np.ndarray | None:
        return np.zeros((4, 4, 3), dtype=np.uint8)


class FakePadFinder(PadFinder):
    """Returns exact body-frame (ahead, left) offset to the pad when scripted in view."""

    needs_frame = True

    def __init__(
        self,
        vehicle: FakeVehicle,
        home: tuple[float, float] = (0.0, 0.0),
        in_view: bool | Callable[[float, Pose, FakeVehicle], bool] = True,
    ):
        self.v = vehicle
        self.home = np.asarray(home, float)
        self.in_view = in_view

    def find(self, frame: np.ndarray | None, pose: Pose, camera: Camera | None) -> np.ndarray | None:
        visible = self.in_view(self.v.t, pose, self.v) if callable(self.in_view) else bool(self.in_view)
        if not visible:
            return None
        d = self.home - np.array([self.v.x, self.v.y], float)
        c, s = np.cos(self.v.heading), np.sin(self.v.heading)
        return np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]], float)


def make_mission(
    *,
    period: float = 0.1,
    battery_fn: Callable[[float, FakeVehicle], float | None] | None = None,
    initial_battery: float = 1.0,
    drain_per_s: float = 0.002,
    charge_per_s: float = 0.05,
    gps_enabled: bool | Callable[[float, FakeVehicle], bool] = True,
    pad_in_view: bool | Callable[[float, Pose, FakeVehicle], bool] = True,
    miss_first_n: int = 0,
    route: Route | None = None,
    energy: EnergyPolicy | None = None,
    cfg: MissionConfig | None = None,
    home: tuple[float, float] = (0.0, 0.0),
) -> tuple[Mission, FakeVehicle, FakeBattery, FakeDock]:
    """Build a Mission wired to honest fake hardware (no MuJoCo, no PX4)."""
    v = FakeVehicle(period=period, x=home[0], y=home[1], z=0.0, heading=0.0)
    dock = FakeDock(v, home=home, miss_first_n=miss_first_n)
    bat = FakeBattery(
        v, dock, level_fn=battery_fn, initial=initial_battery,
        drain_per_s=drain_per_s, charge_per_s=charge_per_s,
    )
    gps = FakeGpsSensor(v, enabled=gps_enabled) if gps_enabled is not False else None
    hw = Hardware(
        vehicle=v,
        motion=FakeMotionSensor(v),
        battery=bat,
        dock=dock,
        gps=gps,
        down_camera=FakeCamera(),
    )
    loc = FusedLocalizer(*home, 0.0)
    rt = route or Lawnmower(4.0, -4.0, 12.0, 4.0, swath=4.0, loop=False, step=4.0)
    steer = PlainSteer(speed=2.0)
    en = energy or EnergyPolicy(flight_time=300.0, cruise=2.0, reserve=0.10, margin=1.4, resume_at=0.95)
    pad = FakePadFinder(v, home=home, in_view=pad_in_view)
    rep = Reporter(path=None)
    m = Mission(hw, loc, rt, steer, en, detectors=[], pad=pad, reporter=rep, cfg=cfg or MissionConfig(), home=np.asarray(home, float))
    return m, v, bat, dock


def run_until(mission: Mission, stop: Callable[[Mission], bool], max_ticks: int = 4000) -> bool:
    """Tick `mission` until `stop(mission)` is true or `max_ticks` elapses."""
    for _ in range(max_ticks):
        if stop(mission):
            return True
        mission.tick()
    return stop(mission)


def state_sequence(mission: Mission) -> list[str]:
    """Return the sequence of states visited, starting with initial CHARGE."""
    return ["CHARGE"] + [to for _, _, to, _ in mission.log.events]
