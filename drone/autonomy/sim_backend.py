"""The simulator's implementations of core.py's interfaces: the worked example a real drone's classes copy.

The world is forest.py's 30 x 30 m birch forest (its --big layout), with the fire, and now people and animals placed by the
seed. Home (the dock) is forest.py's START corner, and the home frame has its origin there.

Noise models (what the real parts do, roughly):
  GPS       5 Hz, 1.5 m white noise + a slowly wandering bias (~1 m), worse under the canopy, can be switched off or
            lost at a set time (jamming, a valley). Receive-only: it never transmits
  motion    optical flow + IMU over a canopy: true body speed with 0.1 m/s white noise, an 8% scale error (flow is scaled by the
            range to whatever is below, and treetops are uneven) that wanders, a 0.1 m/s bias wandering over ~30 s, gyro with a
            small bias, magnetometer heading with 3 degrees of noise and a fixed 5 degree offset, barometer height +-0.1 m.
            Kinder than this (white noise only) and dead reckoning looked as good as GPS, which it isn't
  battery   linear drain over flight_time, 30% more while climbing; charges full in charge_time on the dock
Stand-ins, labelled, sim only (they read the world's own lists, never pictures):
  SimTruthDetector   finds what lies in the down camera's footprint, with misses, position noise and false alarms
  SimPadFinder       the pad's offset when it is in the footprint, with 5 cm noise
  SimBeacon          the dock light's bearing and depression from the true geometry (beacon.py), with noise, misses, a range limit
                     and the forward camera's field of view; added 11-28 after test 3
"""
from __future__ import annotations

import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent)]
import forest  # noqa: E402

from .core import Battery, Camera, Command, Detection, Dock, GpsFix, GpsSensor, Hardware, Motion, MotionSensor, Pose, Vehicle, wrap  # noqa: E402
from .detect import Detector  # noqa: E402
from .beacon import Beacon, Sighting  # noqa: E402
from .land import PadFinder  # noqa: E402

PAD = (1.45, 0.95)  # m: the landing board, x by y. On it: a big ArUco (DICT_4X4_50 id 0, BIG across) read from high up, and a small one
BIG = 0.8           # (id 1, SMALL across) right on the touchdown spot, read in the last metre where the big one no longer fits the picture
SMALL = 0.12
GAP = 0.58          # m from the small marker's centre to the big one's, along the board's x. Home (the dock's contacts) is the small one
PAD_PX = 400        # texture pixels per metre


def pad_texture() -> Path:
    """The board's picture, made once with OpenCV: big marker on the board's +x side, small marker GAP to its -x."""
    out = Path(__file__).resolve().parent / "assets" / "pad_aruco3.png"
    if not out.exists():
        import cv2
        d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        W, H = round(PAD[0] * PAD_PX), round(PAD[1] * PAD_PX)
        img = np.full((H, W), 255, np.uint8)
        for mid, size, cx in ((0, BIG, PAD[0] / 2 + GAP / 2), (1, SMALL, PAD[0] / 2 - GAP / 2)):
            n = round(size * PAD_PX)
            x0, y0 = round(cx * PAD_PX - n / 2), round(H / 2 - n / 2)
            img[y0:y0 + n, x0:x0 + n] = cv2.aruco.generateImageMarker(d, mid, n)
        out.parent.mkdir(exist_ok=True)
        cv2.imwrite(str(out), cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
    return out


CANOPY = 0.6        # m above a tree's top that its crown still reaches
CROWN = 1.0         # m: crown radius
TRUNK = 0.18        # m: trunk radius + the drone


class PatrolWorld(forest.ForestSim):
    """forest.py's big forest, without its trunk-only crash test (wrong above the trees), plus people and animals."""

    def __init__(self, seed: int, people: int = 2, animals: int = 4, wind: bool = False, fire: bool = True, film: bool = False):
        forest.big_world()
        self.n_people, self.n_animals = people, animals     # film.py's looks need the counts while the model is built
        super().__init__(seed, decoys=False, fire=fire, film=film)
        self.trees = [(x, y, float(h)) for (x, y), h in zip(self.plan["trees"], self.plan["heights"])]
        self.pillars = []                                   # DroneSim's own test is trunks at any height
        self.gusts = wind
        self.control.z_max = 12.5
        self.arena = forest.HALF + 12.0                     # room for an 8 m geofence buffer round the patrol (forest.py had 2.5)
        self.home = forest.START.copy()
        rng = np.random.default_rng(seed + 47000)
        lo, hi = -forest.HALF + 1.5, forest.HALF - 1.5
        self.targets = []
        if self.plan["fire"] is not None:
            self.targets.append({"kind": "fire", "pos": np.array(self.plan["fire"], float), "v": np.zeros(2)})
        for kind, n, speed in (("person", people, 0.0), ("animal", animals, 0.3)):
            for _ in range(n):
                while True:
                    p = rng.uniform(lo, hi, 2)
                    if np.hypot(*(p - self.home)) > 6:
                        break
                a = rng.uniform(-np.pi, np.pi)
                self.targets.append({"kind": kind, "pos": p, "v": speed * np.array([np.cos(a), np.sin(a)])})
        self.target_rng = rng

    def _build(self, n_fruit, leader, decoy, people):
        spec = forest.build(self.plan)
        cam_body = spec.body("cf2")
        cam_body.add_camera(name="eye_down", pos=[0, 0, -0.01], xyaxes=[0, -1, 0, 1, 0, 0], fovy=forest.EYE_FOVY * 0.75)
        w = spec.worldbody
        hx, hy = forest.START
        # the pad: two printed ArUco markers on a white board (PAD, BIG, SMALL above), so ArucoPadFinder can land on real pixels
        spec.add_texture(name="pad_aruco", type=mujoco.mjtTexture.mjTEXTURE_2D, file=str(pad_texture()))
        spec.add_material(name="pad_aruco", textures=["", "pad_aruco"], texrepeat=[1, 1], specular=0.0, shininess=0.0)
        # set up like a real dock: the big marker on the side away from the nearest tree, so a crown doesn't hide it (seed 9901 had
        # one over it). The board centre is GAP/2 from home along that direction, so the small marker sits on home
        trees = np.asarray(self.plan["trees"], float).reshape(-1, 2)
        away = np.array([1.0, 0.0])
        if len(trees):
            d = np.array([hx, hy]) - trees[np.argmin(np.hypot(*(trees - [hx, hy]).T))]
            away = d / max(np.linalg.norm(d), 1e-9)
        a = float(np.arctan2(away[1], away[0]))
        w.add_geom(name="pad", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[PAD[0] / 2, PAD[1] / 2, 0.01],
                   pos=[hx + GAP / 2 * away[0], hy + GAP / 2 * away[1], 0.012], quat=[np.cos(a / 2), 0, 0, np.sin(a / 2)],
                   material="pad_aruco", contype=0, conaffinity=0)
        if self.plan["film"]:                               # looks for film.py's camera only (group FILM_ONLY), nothing the drone measures
            from .film import film_props
            film_props(spec, self.n_people, self.n_animals, forest.START)
        return spec

    def move_targets(self, dt: float) -> None:
        for t in self.targets:
            if t["v"].any():
                if self.target_rng.random() < dt / 8:      # animals change direction every ~8 s
                    a = self.target_rng.uniform(-np.pi, np.pi)
                    t["v"] = np.hypot(*t["v"]) * np.array([np.cos(a), np.sin(a)])
                t["pos"] = np.clip(t["pos"] + t["v"] * dt, -forest.HALF + 1, forest.HALF - 1)

    def hit_tree(self) -> bool:
        x, y, z = self.pos
        for tx, ty, h in self.trees:
            d = np.hypot(x - tx, y - ty)
            if (d < TRUNK and z < h) or (d < CROWN and h - 0.8 < z < h + CANOPY):
                return True
        return False


class SimVehicle(Vehicle):
    def __init__(self, world: PatrolWorld, period: float = 0.02):
        self.w, self.period = world, period
        self.ticks = max(1, round(period / world.dt))
        self.parked = False
        self.clock = world.t
        self.pad_error = None
        self.crash_count = 0
        self.last_cmd = Command()
        self.place(world.home, 0.3, 0.0)
        self.land_on_dock()

    @property
    def t(self) -> float:
        return self.clock

    def place(self, xy: np.ndarray, z: float, heading: float) -> None:
        w = self.w
        mujoco.mj_resetDataKeyframe(w.model, w.data, w.model.key("hover").id)
        w.data.qpos[:3] = [xy[0], xy[1], z]
        w.data.qpos[3:7] = [np.cos(heading / 2), 0, 0, np.sin(heading / 2)]
        w.data.time = self.clock
        mujoco.mj_forward(w.model, w.data)
        w.control.reset(z)
        w.crashed = False

    def tick(self, cmd: Command) -> None:
        self.last_cmd = cmd
        if self.parked:
            self.clock += self.period
            self.w.move_targets(self.period)
            return
        for _ in range(self.ticks):
            self.w.step(**cmd.as_dict())
        self.w.move_targets(self.period)
        self.clock = self.w.t
        if self.w.crashed or self.w.hit_tree():
            self.crash_count += 1
            self.w.crashed = True

    def crashed(self) -> bool:
        return bool(self.w.crashed)

    def land_on_dock(self) -> None:
        p = self.w.pos
        if p[2] < 0.6:                                     # motors off this low: it drops onto whatever is below
            self.parked = True
            self.pad_error = float(np.hypot(*(p[:2] - self.w.home)))
            self.heading = self.w.heading

    def take_off(self, height: float) -> None:
        if self.parked:
            p = self.w.pos
            self.parked = False
            self.place(p[:2], 0.3, self.w.heading)
        self.w.control.reset(max(height, float(self.w.pos[2])))


class SimMotion(MotionSensor):
    def __init__(self, v: SimVehicle, seed: int, flow_noise: float = 0.1, scale: float = 0.08, bias: float = 0.1, tau: float = 30.0,
                 gyro_bias: float = 0.003, mag_noise: float = 3.0, mag_offset: float = 5.0):
        self.v = v
        self.rng = np.random.default_rng(seed + 48000)
        self.flow_noise, self.scale_sd, self.bias_sd, self.tau = flow_noise, scale, bias, tau
        self.scale = 1 + self.rng.normal(0, scale)
        self.vbias = self.rng.normal(0, bias, 2)
        self.gyro_bias = self.rng.normal(0, gyro_bias)
        self.mag_noise, self.mag_offset = np.radians(mag_noise), np.radians(mag_offset)

    def read(self) -> Motion:
        w = self.v.w
        h = w.heading
        if self.v.parked:
            return Motion(0.0, 0.0, 0.0, wrap(h + self.mag_offset), 0.0, self.v.t)
        vel = w.data.qvel[:2]
        c, s = np.cos(h), np.sin(h)
        fwd, left = c * vel[0] + s * vel[1], -s * vel[0] + c * vel[1]
        a = np.exp(-self.v.period / self.tau)                       # slow errors wander (Gauss-Markov)
        self.vbias = a * self.vbias + np.sqrt(1 - a * a) * self.rng.normal(0, self.bias_sd, 2)
        self.scale = 1 + a * (self.scale - 1) + np.sqrt(1 - a * a) * self.rng.normal(0, self.scale_sd)
        n = self.rng.normal(0, self.flow_noise, 2) + self.vbias
        yaw_rate = float(w.data.qvel[5]) + self.gyro_bias + self.rng.normal(0, 0.01)
        heading = wrap(h + self.mag_offset + self.rng.normal(0, self.mag_noise))
        z = float(w.pos[2] + self.rng.normal(0, 0.1))
        return Motion(float(fwd * self.scale + n[0]), float(left * self.scale + n[1]), yaw_rate, heading, z, self.v.t)


class SimGps(GpsSensor):
    def __init__(self, v: SimVehicle, seed: int, rate: float = 5.0, noise: float = 1.5, bias: float = 1.0, lost_at: float | None = None, canopy_factor: float = 3.0):
        self.v, self.rate, self.noise, self.bias_size = v, rate, noise, bias
        self.rng = np.random.default_rng(seed + 49000)
        self.bias = self.rng.normal(0, bias, 2)
        self.next = 0.0
        self.lost_at = lost_at
        self.canopy_factor = canopy_factor

    def read(self) -> GpsFix | None:
        t = self.v.t
        if t < self.next or (self.lost_at is not None and t >= self.lost_at):
            return None
        self.next = t + 1 / self.rate
        # bias wanders back toward zero over ~60 s (Gauss-Markov), as a receiver's slow error does
        a = np.exp(-(1 / self.rate) / 60.0)
        self.bias = a * self.bias + np.sqrt(1 - a * a) * self.rng.normal(0, self.bias_size, 2)
        p = self.v.w.pos
        under = p[2] < 5.0
        sd = self.noise * (self.canopy_factor if under else 1.0)
        xy = p[:2] - self.v.w.home + self.bias + self.rng.normal(0, sd, 2)
        return GpsFix(float(xy[0]), float(xy[1]), float(p[2] + self.rng.normal(0, 2 * sd)), float(np.hypot(sd, self.bias_size)), t)


class SimBattery(Battery):
    def __init__(self, v: SimVehicle, flight_time: float, charge_time: float, start: float = 1.0):
        self.v, self.flight_time, self.charge_time = v, flight_time, charge_time
        self.charge = start
        self.last = v.t

    def _update(self) -> None:
        dt, self.last = self.v.t - self.last, self.v.t
        if self.v.parked:
            self.charge = min(1.0, self.charge + dt / self.charge_time)
        else:
            self.charge -= dt / self.flight_time * (1 + 0.3 * max(0.0, self.v.last_cmd.climb))

    def level(self) -> float:
        self._update()
        return self.charge

    def charging(self) -> bool:
        return self.v.parked


class SimDock(Dock):
    def __init__(self, v: SimVehicle, contacts: float = 0.2):
        self.v, self.contacts = v, contacts

    def docked(self) -> bool:
        return self.v.parked and self.v.pad_error is not None and self.v.pad_error < self.contacts


class SimDownCamera(Camera):
    """The down camera's real picture (MuJoCo render). Only made when a detector asks for frames: rendering costs CPU."""

    def __init__(self, v: SimVehicle, width: int = 320, height: int = 240, fps: float | None = None):
        self.v, self.width, self.height = v, width, height
        self.hfov = np.radians(forest.EYE_FOVY * 0.75 * width / height)   # ~5% wider than the true pinhole value (69.9 deg); kept so
                                                                           # tests 1-4 reproduce. ArucoPadFinder reads ~7% long with it
        self.fps, self.last_t, self.last = fps, -1e9, None
        self.tilt = None

    def frame(self) -> np.ndarray | None:
        """fps: a new picture only that often (a real camera's rate, and rendering costs CPU); between them the last one."""
        if self.fps is not None and self.last is not None and self.v.t - self.last_t < 1 / self.fps - 1e-9:
            return self.last
        self.last_t, self.last = self.v.t, self.v.w.eyes(self.width, self.height, names=("down",))["down"]
        self.tilt = self._tilt()
        return self.last

    def _tilt(self) -> np.ndarray:
        """Body -> level frame with the heading kept: roll and pitch only, as an IMU gives them (1 degree of noise left out)."""
        R = np.zeros(9)
        mujoco.mju_quat2Mat(R, self.v.w.data.qpos[3:7])
        R = R.reshape(3, 3)                                     # body -> world
        yaw = np.arctan2(R[1, 0], R[0, 0])
        c, s = np.cos(yaw), np.sin(yaw)
        return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) @ R


def _footprint(pose_true: np.ndarray, camera: Camera) -> float:
    _p = np.asarray(pose_true, float)
    if _p.ndim != 1 or _p.size < 3 or not np.isfinite(_p[:3]).all() or _p[2] < 0:
        raise ValueError(f"pose_true must be finite with non-negative height, not {pose_true!r}")
    if isinstance(camera.hfov,bool) or np.ndim(camera.hfov) != 0 or not np.isfinite(camera.hfov) or not 0 < camera.hfov < np.pi:
        raise ValueError(f"camera.hfov must be finite and in (0,pi), not {camera.hfov!r}")
    return float(pose_true[2] * np.tan(camera.hfov / 2) * 0.75)    # radius of the circle inside the picture


class SimTruthDetector(Detector):
    """STAND-IN, sim only: reads the world's list of targets. A target inside the footprint is found with probability
    `hit` a second; its reported position = estimated pose + true offset + noise, so localisation error carries through."""
    needs_frame = False

    def __init__(self, world: PatrolWorld, v: SimVehicle, camera: Camera, seed: int, hit: float = 1.5, noise: float = 0.8, false_per_min: float = 0.3):
        self.w, self.v, self.cam = world, v, camera
        self.rng = np.random.default_rng(seed + 50000)
        self.hit, self.noise, self.false_rate = hit, noise, false_per_min / 60

    def detect(self, frame, pose: Pose, camera) -> list[Detection]:
        dt = self.v.period
        p = self.w.pos
        r = _footprint(p, self.cam)
        out = []
        for t in self.w.targets:
            off = t["pos"] - p[:2]
            if np.hypot(*off) < r and self.rng.random() < self.hit * dt:
                est = pose.xy + off + self.rng.normal(0, self.noise, 2)
                out.append(Detection(t["kind"], float(est[0]), float(est[1]), 0.9, pose.t, "sim-truth"))
        if self.rng.random() < self.false_rate * dt:
            a, d = self.rng.uniform(-np.pi, np.pi), self.rng.uniform(0, r)
            est = pose.xy + d * np.array([np.cos(a), np.sin(a)])
            out.append(Detection(self.rng.choice(["fire", "person", "animal"]), float(est[0]), float(est[1]), 0.5, pose.t, "sim-truth-false"))
        return out


class SimPadFinder(PadFinder):
    """STAND-IN, sim only: the pad's true offset when it's in the down camera's footprint and its marker is big enough in the
    picture to read (at least min_px across on a `pixels`-wide camera; a 0.6 m marker on 640 px reads to ~12.8 m up), 5 cm noise.
    ArucoPadFinder is the real one."""
    needs_frame = False

    def __init__(self, world: PatrolWorld, camera: Camera, seed: int, marker: float = 0.6, pixels: int = 640, min_px: float = 20.0):
        self.w, self.cam = world, camera
        self.rng = np.random.default_rng(seed + 51000)
        self.marker, self.pixels, self.min_px = marker, pixels, min_px

    def find(self, frame, pose, camera):
        p = self.w.pos
        off = self.w.home - p[:2]
        px = self.marker / (2 * max(p[2], 0.05) * np.tan(self.cam.hfov / 2)) * self.pixels
        if np.hypot(*off) > _footprint(p, self.cam) or px < self.min_px:
            return None
        h = self.w.heading
        c, s = np.cos(h), np.sin(h)
        return np.array([c * off[0] + s * off[1], -s * off[0] + c * off[1]]) + self.rng.normal(0, 0.05, 2)


class SimBeacon(Beacon):
    """STAND-IN, sim only: the dock light (a strobe on a 1 m mast) as a forward camera tilted 30 degrees down would see it.
    Seen when it's inside the camera's view (90 x 60 degrees), within `reach` m, and the drone is above the canopy (under it the
    leaves hide it). 5 sightings a second, 20% lost (glare, a branch in the way), bearing +-1.5 degrees, depression +-1 degree.
    Range limit 35 m: a 1 W strobe against daylight reads further than that to a small camera, so this is the cautious end."""

    def __init__(self, world: PatrolWorld, v: SimVehicle, seed: int, reach: float = 35.0, rate: float = 5.0, lose: float = 0.2,
                 bearing_sd: float = 1.5, depression_sd: float = 1.0, pitch: float = 30.0, hfov: float = 90.0, vfov: float = 60.0):
        self.w, self.v = world, v
        self.rng = np.random.default_rng(seed + 52000)
        self.reach, self.rate, self.lose = reach, rate, lose
        self.bearing_sd, self.depression_sd = np.radians(bearing_sd), np.radians(depression_sd)
        self.pitch, self.hfov, self.vfov = np.radians(pitch), np.radians(hfov), np.radians(vfov)
        self.next = 0.0

    def read(self) -> Sighting | None:
        t = self.v.t
        if t < self.next or self.v.parked:
            return None
        self.next = t + 1 / self.rate
        p = self.w.pos
        off = self.w.home - p[:2]
        d = float(np.hypot(*off))
        dz = p[2] - self.mast
        if d > self.reach or p[2] < 5.0 or dz <= 0 or self.rng.random() < self.lose:
            return None
        bearing = wrap(float(np.arctan2(off[1], off[0])) - self.w.heading)
        dep = float(np.arctan2(dz, d))
        if abs(bearing) > self.hfov / 2 or abs(dep - self.pitch) > self.vfov / 2:
            return None
        return Sighting(bearing + float(self.rng.normal(0, self.bearing_sd)), dep + float(self.rng.normal(0, self.depression_sd)), t)


def sim_hardware(seed: int, flight_time: float, charge_time: float, gps: bool = True, gps_lost_at: float | None = None,
                 camera_frames: bool = False, wind: bool = False, film: bool = False, beacon: bool = True, camera: tuple | None = None) -> tuple[Hardware, PatrolWorld, SimVehicle]:
    if isinstance(seed,bool) or not isinstance(seed,(int,np.integer)) or seed < 0:
        raise ValueError(f"seed must be a non-negative integer, not {seed!r}")
    for _name,_v in (("flight_time",flight_time),("charge_time",charge_time)):
        if isinstance(_v,bool) or np.ndim(_v) != 0 or not np.isfinite(_v) or _v <= 0:
            raise ValueError(f"{_name} must be finite and positive, not {_v!r}")
    if gps_lost_at is not None and (isinstance(gps_lost_at,bool) or np.ndim(gps_lost_at) != 0 or not np.isfinite(gps_lost_at) or gps_lost_at < 0):
        raise ValueError(f"gps_lost_at must be None or finite and non-negative, not {gps_lost_at!r}")
    if camera is not None and (not isinstance(camera,(tuple,list)) or not 1 <= len(camera) <= 3):
        raise ValueError(f"camera must be None or a (width,height[,fps]) tuple, not {camera!r}")
    world = PatrolWorld(seed, wind=wind, film=film)
    v = SimVehicle(world)
    cam = SimDownCamera(v) if camera is None else SimDownCamera(v, *camera)
    hw = Hardware(vehicle=v, motion=SimMotion(v, seed), battery=SimBattery(v, flight_time, charge_time),
                  dock=SimDock(v), gps=SimGps(v, seed, lost_at=gps_lost_at) if gps else None, down_camera=cam, beacon=SimBeacon(world, v, seed) if beacon else None)
    return hw, world, v
