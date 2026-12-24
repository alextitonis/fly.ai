"""The last metres onto the charging pad. GPS gets it within a few metres; the downward camera finds the pad's marker."""
from __future__ import annotations

from abc import ABC, abstractmethod

import math

import numpy as np

from .core import Camera, Command, Pose, wrap


class PadFinder(ABC):
    @abstractmethod
    def find(self, frame: np.ndarray | None, pose: Pose, camera: Camera | None) -> np.ndarray | None:
        """Where the pad is from the drone, (ahead, left) in metres, or None if not in view."""


class ArucoPadFinder(PadFinder):
    """Printed ArUco markers on the pad, seen by a camera looking straight down. For real hardware; OpenCV only.

    markers: {id: (dx, dy)}, the touchdown spot from that marker's centre in metres, along the marker's own x (its top edge,
    left to right) and y (toward its top edge, as in OpenCV's marker frame). A big marker reads from high up, a small one on the spot itself reads in the last metre, where the
    big one no longer fits the picture (a common precision-landing layout). The small one wins when it's at least
    `min_px` across. Each corner is projected to the ground with the camera's tilt (the IMU's roll and pitch) when the
    camera gives it; without it a 5 degree lean at 6 m reads 0.5 m off."""

    def __init__(self, markers: dict | None = None, dictionary: int | None = None, min_px: float = 24.0):
        import cv2
        self.cv2 = cv2
        d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50 if dictionary is None else dictionary)
        self.det = cv2.aruco.ArucoDetector(d, cv2.aruco.DetectorParameters())
        self.markers = {0: (0.0, 0.0)} if markers is None else markers
        self.min_px = min_px

    def _ground(self, pts: np.ndarray, w: int, h: int, z: float, camera) -> np.ndarray | None:
        u, v = (pts[:, 0] - w / 2) / (w / 2), (pts[:, 1] - h / 2) / (h / 2)   # -1..1, + = right, + = down the picture
        th = np.tan(camera.hfov / 2)
        rays = np.stack([-v * th * h / w, -u * th, -np.ones_like(u)])        # body frame (ahead, left, up); top of the picture = ahead
        tilt = getattr(camera, "tilt", None)
        if tilt is not None:
            rays = np.asarray(tilt) @ rays
        if (rays[2] > -0.05).any():
            return None
        return (rays[:2] * (z / -rays[2])).T

    def find(self, frame, pose, camera):
        if frame is None or camera is None:
            return None
        gray = self.cv2.cvtColor(frame, self.cv2.COLOR_RGB2GRAY)
        corners, ids, _ = self.det.detectMarkers(gray)
        if ids is None:
            return None
        h, w = gray.shape
        seen = []
        for mid, c in zip(ids.ravel(), corners):
            if int(mid) not in self.markers:
                continue
            c = c[0]
            g = self._ground(np.vstack([c.mean(0), c]), w, h, pose.z, camera)
            if g is None:
                continue
            ex = g[2] - g[1]                                   # top-left -> top-right corner: the marker's x on the ground
            ex /= max(np.linalg.norm(ex), 1e-9)
            ey = np.array([-ex[1], ex[0]])
            dx, dy = self.markers[int(mid)]
            seen.append((float(np.linalg.norm(c[1] - c[0])), dx == 0 and dy == 0, g[0] + dx * ex + dy * ey))
        if not seen:
            return None
        close = [x for x in seen if x[1] and x[0] >= self.min_px]
        return (close or sorted(seen, key=lambda x: -x[0]))[0][2]


class TrackedPad(PadFinder):
    """Keeps the pad when the camera loses it for a moment (ours). Below about 1 m a 0.6 m marker no longer fits in the down
    camera's picture, and a frame can miss it in passing; the last sighting is kept as a point on the ground and, for a short
    while, its offset is worked out from the drone's own position estimate, which drifts only centimetres in a few seconds."""

    def __init__(self, finder: PadFinder, hold: float = 0.5, hold_low: float = 4.0, low: float = 1.2):
        self.finder, self.hold, self.hold_low, self.low = finder, hold, hold_low, low
        self.needs_frame = getattr(finder, "needs_frame", True)
        self.seen_at: np.ndarray | None = None
        self.seen_t = -1e9

    def find(self, frame, pose, camera):
        c, s = np.cos(pose.heading), np.sin(pose.heading)
        off = self.finder.find(frame, pose, camera)
        if off is not None:
            self.seen_at = pose.xy + np.array([c * off[0] - s * off[1], s * off[0] + c * off[1]])
            self.seen_t = pose.t
            return off
        if self.seen_at is None or pose.t - self.seen_t > (self.hold_low if pose.z < self.low else self.hold):
            return None
        d = self.seen_at - pose.xy
        return np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]])


class Lander:
    """Centre over the pad, then come down while staying centred. Ours."""

    def __init__(self, descend: float = 0.5, centred: float = 0.25, touch: float = 0.25, gain: float = 0.8, touch_dist: float = 0.08,
                 face: float = 1.0, lateral: bool = False):
        """touch_dist: m off the pad's centre that still counts for touchdown (and inside which it stops turning to face it).
        0.08 suits the MuJoCo drone; PX4's slower velocity loop circles 0.3-0.5 m and needs more (run_px4.py, 12-03).
        face: forward speed goes with cos(bearing)**face, so a higher value turns to face the pad before closing in instead of
        swinging past it (PX4, 12-10). 1.0 is the original.
        lateral: slide straight onto the pad (forward and left at once, no turning), as a quad can; off by default (12-10)."""
        self.descend, self.centred, self.touch, self.gain, self.touch_dist, self.face = descend, centred, touch, gain, touch_dist, face
        self.lateral = lateral

    def command(self, offset: np.ndarray | None, pose: Pose, fallback: np.ndarray) -> tuple[Command, bool]:
        """offset: the pad from the camera, or None; fallback: (ahead, left) to home from the position estimate.
        Returns the command and whether it's low and centred enough to touch down."""
        o = offset if offset is not None else fallback
        # A non-finite offset or height is unknown, not a direction: NaN used
        # to flow into a NaN forward/yaw command, an infinite offset read as
        # full speed ahead, and a NaN height still descended. Hover instead;
        # the mission's land timeout climbs and retries.
        try:
            known = math.isfinite(pose.z) and all(math.isfinite(float(v)) for v in o)
        except (TypeError, ValueError, OverflowError):
            known = False
        if not known:
            return Command(), False
        dist = float(np.hypot(*o))
        bearing = float(np.arctan2(o[1], o[0]))
        yaw = 0.0 if dist < self.touch_dist else float(np.clip(2.0 * wrap(bearing), -1.5, 1.5))
        forward = float(np.clip(self.gain * dist * max(0.0, np.cos(bearing)) ** self.face, 0.0, 1.0))
        if self.lateral:
            v = self.gain * np.asarray(o, float)
            n = float(np.hypot(*v))
            v = v * (min(n, 1.0) / n) if n > 0 else v
            forward, left, yaw = float(v[0]), float(v[1]), 0.0
        else:
            left = 0.0
        rate = self.descend if pose.z > 1.2 else self.descend * 0.4          # slow for the last metre, or it drifts off the pad on the way down
        ok = dist < (self.centred if pose.z > 1.2 else self.centred / 2)
        climb = -rate if (offset is not None and ok) else 0.0                # off centre: hold height and close in
        return Command(forward, climb, yaw, left), offset is not None and dist < self.touch_dist and pose.z < self.touch
