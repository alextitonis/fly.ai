"""The hardware classes over MAVLink, for a PX4 flight controller (12-03, PLAN 7e). First flown against PX4 SITL (run_px4.py).

The mission, localizer, route, steering and lander run unchanged; only these classes know about MAVLink:
  MavVehicle   Command (forward, climb, yaw rate) -> SET_POSITION_TARGET_LOCAL_NED velocity + yaw-rate setpoints in OFFBOARD.
               take_off: stream setpoints, switch to OFFBOARD, arm. land_on_dock: below 0.6 m, AUTO.LAND (it finishes the last
               bit and disarms). Time is the flight controller's own clock (time_boot_ms), so a sped-up SITL runs the mission
               sped up too: tick() returns once that clock has moved one period on.
  MavMotion    LOCAL_POSITION_NED velocity turned into the body frame + ATTITUDE yaw rate and heading, height from the same.
               STAND-IN: on a real drone the velocity would be OPTICAL_FLOW_RAD; PX4's own estimate already fuses GPS,
               so with GPS gone it is not an independent motion sensor. Fine for flying the patrol; not for no-GPS tests.
  MavGps       GPS_RAW_INT through geo.HomeFrame (home = the first good fix on the ground).
  MavBattery   SYS_STATUS battery_remaining. charging() = on the dock with the motors off.
  MavDock      on the dock = disarmed within `contacts` m of home. A real dock would report its charger's contact signal.
  MavPadFinder STAND-IN like SimPadFinder: home's offset from PX4's position estimate, when it would be in the camera's view.

Frames: ours is east-north-up with heading counter-clockwise from east; MAVLink's is north-east-down with yaw clockwise
from north. heading = pi/2 - yaw, yaw_rate = -yawspeed.
"""
from __future__ import annotations

import struct
import time

import numpy as np
from pymavlink import mavutil

from .core import Battery, Command, Dock, GpsFix, GpsSensor, Motion, MotionSensor, Vehicle, wrap
from .geo import HomeFrame
from .land import PadFinder

PX4_OFFBOARD = 6                    # PX4 main modes (custom_mode = main << 16 | sub << 24)
PX4_AUTO, PX4_AUTO_LAND = 4, 6
VEL_YAWRATE = 0b0000_0101_1100_0111  # SET_POSITION_TARGET type mask: use vx vy vz and yaw rate only
DOWNWARD = 25                       # MAV_SENSOR_ROTATION_PITCH_270: the DISTANCE_SENSOR orientation that faces the ground


def px4_mode(custom_mode: int) -> tuple[int, int]:
    return (custom_mode >> 16) & 0xFF, (custom_mode >> 24) & 0xFF


class MavLinkIO:
    """One MAVLink connection and the newest of each message we use. Everything else reads from here."""

    WANT = {"ODOMETRY": 50, "LOCAL_POSITION_NED": 50, "DISTANCE_SENSOR": 20, "GPS_RAW_INT": 10, "SYS_STATUS": 2, "ESTIMATOR_STATUS": 2,
            "EXTENDED_SYS_STATE": 5, "HEARTBEAT": 2}

    def __init__(self, address: str, timeout: float = 30.0):
        self.c = mavutil.mavlink_connection(address, source_system=245, source_component=190)
        self.last: dict[str, object] = {}
        self.boot_ms = 0
        self.seen_ms: dict[str, int] = {}              # flight-controller clock when each message type last arrived
        self.wall = time.time()
        self.statustext: list[tuple[int, str]] = []
        self.texts_seen = 0
        t_end = time.time() + timeout
        while time.time() < t_end:                     # PX4 answers once it has heard from us
            self.c.mav.heartbeat_send(mavutil.mavlink.MAV_TYPE_ONBOARD_CONTROLLER, mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0)
            m = self.c.recv_match(type="HEARTBEAT", blocking=True, timeout=1.0)
            if m is not None and m.get_srcComponent() == 1:
                self.c.target_system, self.c.target_component = m.get_srcSystem(), 1
                break
        else:
            raise ConnectionError(f"no PX4 heartbeat on {address}")
        for name, hz in self.WANT.items():
            msg_id = getattr(mavutil.mavlink, f"MAVLINK_MSG_ID_{name}")
            self.command(mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, msg_id, int(1e6 / hz))
        self.pump(0.5)

    def command(self, cmd: int, *p: float) -> None:
        p = list(p) + [0.0] * (7 - len(p))
        self.c.mav.command_long_send(self.c.target_system, self.c.target_component, cmd, 0, *p)

    def pump(self, wall_s: float = 0.0) -> None:
        """Read everything waiting (and keep reading for wall_s seconds)."""
        t_end = time.time() + wall_s
        while True:
            m = self.c.recv_match(blocking=wall_s > 0, timeout=max(0.0, min(0.05, t_end - time.time())))
            if m is None:
                if time.time() >= t_end:
                    return
                continue
            name = m.get_type()
            if name == "BAD_DATA" or m.get_srcSystem() != self.c.target_system:
                continue
            # height() reads last["DISTANCE_SENSOR"] as the down rangefinder: a forward or upward
            # sensor's reading must not overwrite it (PX4 streams every fitted distance sensor).
            if name != "DISTANCE_SENSOR" or getattr(m, "orientation", DOWNWARD) == DOWNWARD:
                self.last[name] = m
            if hasattr(m, "time_boot_ms"):
                self.boot_ms = max(self.boot_ms, int(m.time_boot_ms))
                self.wall = time.time()
            self.seen_ms[name] = self.boot_ms
            if name == "STATUSTEXT":
                self.statustext.append((self.boot_ms, m.text))
            if name == "HEARTBEAT" and time.time() - getattr(self, "_hb", 0) > 0.5:
                self._hb = time.time()
                self.c.mav.heartbeat_send(mavutil.mavlink.MAV_TYPE_ONBOARD_CONTROLLER, mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0)

    def wait_boot(self, target_ms: int, wall_timeout: float = 2.0) -> bool:
        """Read until the flight controller's clock reaches target_ms. False if it stalls (link or SITL gone)."""
        t_end = time.time() + wall_timeout
        while self.boot_ms < target_ms:
            if time.time() > t_end:
                return False
            m = self.c.recv_match(blocking=True, timeout=0.05)
            if m is not None:
                name = m.get_type()
                if name != "BAD_DATA" and m.get_srcSystem() == self.c.target_system:
                    self.last[name] = m
                    if hasattr(m, "time_boot_ms"):
                        self.boot_ms = max(self.boot_ms, int(m.time_boot_ms))
                    self.seen_ms[name] = self.boot_ms
                    if name == "STATUSTEXT":
                        self.statustext.append((self.boot_ms, m.text))
        return True

    @property
    def armed(self) -> bool:
        hb = self.last.get("HEARTBEAT")
        return hb is not None and bool(hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)

    @property
    def mode(self) -> tuple[int, int]:
        hb = self.last.get("HEARTBEAT")
        return px4_mode(hb.custom_mode) if hb is not None else (0, 0)

    def set_mode(self, main: int, sub: int = 0) -> None:
        self.command(mavutil.mavlink.MAV_CMD_DO_SET_MODE, mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, main, sub)

    def arm(self, on: bool) -> None:
        self.command(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1.0 if on else 0.0)

    def set_param(self, name: str, value: float | int) -> None:
        if isinstance(value, int):                     # PX4 takes an int32 bit-for-bit in the float field
            v, kind = struct.unpack("<f", struct.pack("<i", value))[0], mavutil.mavlink.MAV_PARAM_TYPE_INT32
        else:
            v, kind = float(value), mavutil.mavlink.MAV_PARAM_TYPE_REAL32
        for _ in range(3):
            self.c.mav.param_set_send(self.c.target_system, self.c.target_component, name.encode(), v, kind)
            t_end = time.time() + 2.0
            while time.time() < t_end:
                m = self.c.recv_match(type="PARAM_VALUE", blocking=True, timeout=0.5)
                if m is not None and m.param_id == name:
                    return
        raise RuntimeError(f"PX4 did not confirm {name}")

    def wait_ready(self, wall_timeout: float = 120.0) -> None:
        """Until PX4's estimator has attitude and an absolute position good to 1 m, then fix home where the drone sits.
        Its first 30-60 s after boot drift by metres (flags 228, 186 m accuracy at 30 s in SIH)."""
        t_end = time.time() + wall_timeout
        while time.time() < t_end:
            self.pump(0.5)
            e = self.last.get("ESTIMATOR_STATUS")
            if e is not None and e.flags & 1 and e.flags & 16 and not e.flags & 128 and e.pos_horiz_accuracy < 1.0 and "LOCAL_POSITION_NED" in self.last:
                fixes, seen = [], None                 # a few seconds more to settle; average the GPS for home
                t_fix = time.time() + 3.0
                while time.time() < t_fix:
                    self.pump(0.05)
                    g = self.last.get("GPS_RAW_INT")
                    if g is not None and g.fix_type >= 3 and g.time_usec != seen:
                        seen = g.time_usec
                        fixes.append((g.lat / 1e7, g.lon / 1e7, g.alt / 1000.0))
                self.gps_home = HomeFrame(*np.mean(fixes, axis=0)) if fixes else None
                lp = self.last["LOCAL_POSITION_NED"]
                self.home_ne = (lp.x, lp.y)
                self.home_d = lp.z
                return
        raise TimeoutError("PX4's estimator never settled")

    # what the other classes read
    def heading(self) -> float:
        o = self.last.get("ODOMETRY")
        if o is not None:                              # PX4's onboard link streams ODOMETRY, not ATTITUDE
            w, x, y, z = o.q
            return wrap(np.pi / 2 - np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        a = self.last.get("ATTITUDE")
        return wrap(np.pi / 2 - a.yaw) if a is not None else 0.0

    def yaw_rate(self) -> float:
        """Ours: + = counter-clockwise."""
        o = self.last.get("ODOMETRY")
        if o is not None:
            return -float(o.yawspeed)
        a = self.last.get("ATTITUDE")
        return -float(a.yawspeed) if a is not None else 0.0

    def height(self) -> float:
        """Above the ground: the down rangefinder when it has a fresh reading, else the estimate's height over home."""
        d = self.last.get("DISTANCE_SENSOR")
        # Only a downward reading inside the sensor's own measuring range is a height: a forward
        # obstacle sensor's distance, or a below-minimum return (0 cm when the sensor has no valid
        # echo), would otherwise read as the drone's height and the lander would trust it.
        if (d is not None and getattr(d, "orientation", DOWNWARD) == DOWNWARD
                and self.boot_ms - d.time_boot_ms < 500
                and getattr(d, "min_distance", 0) <= d.current_distance < d.max_distance):
            return d.current_distance / 100.0
        lp = self.last.get("LOCAL_POSITION_NED")
        return float(getattr(self, "home_d", 0.0) - lp.z) if lp is not None else 0.0

    def local(self) -> np.ndarray:
        """PX4's position estimate in our frame: east, north (m) of home, and height above the ground."""
        lp = self.last.get("LOCAL_POSITION_NED")
        if lp is None:
            return np.zeros(3)
        hn, he = getattr(self, "home_ne", (0.0, 0.0))
        return np.array([lp.y - he, lp.x - hn, self.height()])


class MavVehicle(Vehicle):
    def __init__(self, io: MavLinkIO, period: float = 0.02, home: np.ndarray | None = None):
        self.io, self.period = io, period
        self.t0 = io.boot_ms
        self.target_ms = io.boot_ms
        self.home = np.zeros(2) if home is None else np.asarray(home, float)
        self.parked = not io.armed
        self.pad_error: float | None = None
        self.pad_errors: list[float] = []
        self.last_cmd = Command()
        self.stalls = 0
        self.lost_offboard: list[tuple[float, tuple]] = []    # times it left OFFBOARD while flying, not by our choice
        self.z_target: float | None = None                     # m above ground that climb commands move (as the sim's controller)

    @property
    def t(self) -> float:
        return (self.io.boot_ms - self.t0) / 1000.0

    def _send(self, cmd: Command, up: float | None = None) -> None:
        h = self.io.heading()
        north = cmd.forward * np.sin(h) + cmd.left * np.cos(h)     # left = the heading turned 90 degrees counter-clockwise
        east = cmd.forward * np.cos(h) - cmd.left * np.sin(h)
        up = cmd.climb if up is None else up
        self.io.c.mav.set_position_target_local_ned_send(
            0, self.io.c.target_system, self.io.c.target_component, mavutil.mavlink.MAV_FRAME_LOCAL_NED, VEL_YAWRATE,
            0, 0, 0, north, east, -up, 0, 0, 0, 0, -cmd.yaw_rate)

    def _up(self, cmd: Command) -> float:
        """climb moves a height target that is held against the rangefinder, as the sim's controller does. Sent as plain
        vertical speed, PX4 holds its own estimate's height, which drifts: test 8 sank 0.35 m onto the ground off the pad."""
        z = self.io.height()
        if self.z_target is None:
            self.z_target = z
        self.z_target = float(np.clip(self.z_target + cmd.climb * self.period, z - 1.5, z + 1.5))
        return float(np.clip(cmd.climb + 1.0 * (self.z_target - z), -1.5, 1.5))

    def tick(self, cmd: Command) -> None:
        self.last_cmd = cmd
        if not self.parked:
            self._send(cmd, self._up(cmd))
            if self.io.mode[0] != PX4_OFFBOARD and self.io.armed:
                self.lost_offboard.append((round(self.t, 2), self.io.mode))
        self.target_ms = max(self.target_ms + int(self.period * 1000), self.io.boot_ms)
        if not self.io.wait_boot(self.target_ms):
            self.stalls += 1
        self.io.pump()

    def _hold(self, seconds: float, cmd: Command | None = None, until=None) -> bool:
        """Keep the link (and setpoints, if cmd) going for `seconds` of the controller's time, or until until() is true."""
        end = self.io.boot_ms + int(seconds * 1000)
        while self.io.boot_ms < end:
            if cmd is not None:
                self._send(cmd)
            if not self.io.wait_boot(self.io.boot_ms + int(self.period * 1000)):
                self.stalls += 1
            self.io.pump()
            if until is not None and until():
                self.target_ms = self.io.boot_ms
                return True
        self.target_ms = self.io.boot_ms
        return until is None

    def land_on_dock(self) -> None:
        if self.parked or self.io.local()[2] > 0.6:              # same rule as the sim: motors off only this low
            return
        # straight down where it is, then motors off (AUTO.LAND from here drifted up to 1.4 m in test 8 while its detector decided)
        self._hold(3.0, Command(0.0, -0.8, 0.0), until=lambda: self.io.height() < 0.08)
        self.io.arm(False)
        if not self._hold(2.0, until=lambda: not self.io.armed):
            self.io.command(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0.0, 21196.0)   # PX4 not sure it has landed: force it
            self._hold(2.0, until=lambda: not self.io.armed)
        self.z_target = None
        self.parked = not self.io.armed
        self.pad_error = float(np.hypot(*(self.io.local()[:2] - self.home)))
        self.pad_errors.append(round(self.pad_error, 3))

    def take_off(self, height: float) -> None:
        if not self.parked:
            return
        zero = Command()
        self._hold(1.0, zero)                                     # PX4 wants setpoints before it will enter OFFBOARD
        for _ in range(5):
            self.io.set_mode(PX4_OFFBOARD)
            self.io.arm(True)
            if self._hold(2.0, zero, until=lambda: self.io.armed and self.io.mode[0] == PX4_OFFBOARD):
                self.parked = False
                self.z_target = float(height)
                return
        raise RuntimeError("PX4 would not arm in OFFBOARD: " + "; ".join(t for _, t in self.io.statustext[-5:]))

    def crashed(self) -> bool:
        return False


class MavMotion(MotionSensor):
    def __init__(self, v: MavVehicle):
        self.v = v

    def read(self) -> Motion:
        io = self.v.io
        lp = io.last.get("LOCAL_POSITION_NED")
        h = io.heading()
        if lp is None:
            return Motion(0.0, 0.0, 0.0, h, 0.0, self.v.t)
        ve, vn = lp.vy, lp.vx
        c, s = np.cos(h), np.sin(h)
        return Motion(float(c * ve + s * vn), float(-s * ve + c * vn), io.yaw_rate(), h, io.height(), self.v.t)


class MavGps(GpsSensor):
    def __init__(self, v: MavVehicle):
        self.v, self.frame, self.seen = v, None, None

    def read(self) -> GpsFix | None:
        g = self.v.io.last.get("GPS_RAW_INT")
        if g is None or g.fix_type < 3 or g.time_usec == self.seen:
            return None
        self.seen = g.time_usec
        lat, lon, alt = g.lat / 1e7, g.lon / 1e7, g.alt / 1000.0
        if self.frame is None:
            self.frame = getattr(self.v.io, "gps_home", None) or HomeFrame(lat, lon, alt)
        x, y, z = self.frame.to_local(lat, lon, alt)
        h_acc = getattr(g, "h_acc", 0) or 0
        acc = h_acc / 1000.0 if h_acc > 0 else max(g.eph, 1) / 100.0 * 1.5
        return GpsFix(x, y, z, float(max(acc, 0.3)), self.v.t)


class MavBattery(Battery):
    def __init__(self, v: MavVehicle):
        self.v = v

    STALE_MS = 2000                                    # SYS_STATUS streams at 2 Hz: 4 missed and it's stale

    def level(self) -> float | None:
        """None = unknown (no SYS_STATUS, PX4's -1 'unknown', or stale): never read an unknown pack as full."""
        io = self.v.io
        s = io.last.get("SYS_STATUS")
        if s is None or not 0 <= s.battery_remaining <= 100 or io.boot_ms - io.seen_ms.get("SYS_STATUS", 0) > self.STALE_MS:
            return None
        return s.battery_remaining / 100.0

    def charging(self) -> bool:
        return self.v.parked


class MavDock(Dock):
    def __init__(self, v: MavVehicle, contacts: float = 0.5):
        self.v, self.contacts = v, contacts

    def docked(self) -> bool:
        return self.v.parked and self.v.pad_error is not None and self.v.pad_error < self.contacts


class MavPadFinder(PadFinder):
    """STAND-IN (no camera in SITL): home from PX4's position estimate when it would be in a 70 degree down camera's view
    and a 0.6 m marker reads (below ~12.8 m), as SimPadFinder does. Real hardware: ArucoPadFinder on the down camera."""
    needs_frame = False

    def __init__(self, v: MavVehicle, hfov: float = np.radians(70), marker: float = 0.6, pixels: int = 640, min_px: float = 20.0):
        self.v, self.hfov, self.marker, self.pixels, self.min_px = v, hfov, marker, pixels, min_px

    def find(self, frame, pose, camera):
        p = self.v.io.local()
        off = self.v.home - p[:2]
        z = max(p[2], 0.05)
        if np.hypot(*off) > z * np.tan(self.hfov / 2) or self.marker / (2 * z * np.tan(self.hfov / 2)) * self.pixels < self.min_px:
            return None
        h = self.v.io.heading()
        c, s = np.cos(h), np.sin(h)
        return np.array([c * off[0] + s * off[1], -s * off[0] + c * off[1]])
