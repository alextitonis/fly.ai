"""Where am I? GPS when there is a fix, the drone's own motion sensing between fixes and when GPS is gone.

A small Kalman filter on horizontal position: the motion sensor (optical flow + IMU) predicts, GPS corrects. Heading comes
from the magnetometer if there is one, else from integrating the yaw rate. With no GPS at all it is dead reckoning and
the uncertainty (Pose.sigma) grows, which the mission uses to decide when to head home.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from .core import GpsFix, Motion, Pose, wrap


class Localizer(ABC):
    @abstractmethod
    def predict(self, m: Motion, dt: float) -> None: ...

    @abstractmethod
    def correct(self, fix: GpsFix) -> None: ...

    @abstractmethod
    def pose(self) -> Pose: ...

    def correct_xy(self, xy: np.ndarray, R: np.ndarray) -> bool:
        """A position fix with its own 2 x 2 covariance (the dock light, beacon.py). Ignored unless a localizer uses it."""
        return False

    def reset(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0) -> None:
        """Known position: sitting on the dock."""


class FusedLocalizer(Localizer):
    drift = 0.5              # m per sqrt(s): how fast own-motion uncertainty grows. 0.3 was overconfident: true error 7.5 m at sigma ~4 (dev 9900, 11-05)
    gate = 5.0               # a fix more than this many sigma off the estimate is dropped (multipath, spoofing)
    heading_blend = 0.02     # how much of the magnetometer each tick, against the integrated gyro

    scale_drift = 0.12       # fraction of the distance flown since the last fix that may be wrong in one direction (12-01). Own-motion
                             # errors from a speed scale (flow over uneven treetops) and a slow bias add up along the path rather than
                             # averaging out, so the random-walk term alone was overconfident: test 5's n9954 read ~25% slow over 41 m and
                             # claimed 3.4 m while 12.6 m off. Kept apart, then folded into P when a fix arrives. 0 = the old filter

    def __init__(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0, scale_drift: float | None = None):
        if scale_drift is not None:
            self.scale_drift = scale_drift
        self.reset(x, y, heading)
        self.fixes = self.rejected = 0

    def reset(self, x: float = 0.0, y: float = 0.0, heading: float = 0.0) -> None:
        self.p = np.array([x, y], float)
        self.P = np.eye(2) * 0.05 ** 2
        self.h = float(heading)
        self.z = 0.0
        self.t = 0.0
        self.run = 0.0       # m: the along-path error bound since the last fix (scale_drift x distance)

    def predict(self, m: Motion, dt: float) -> None:
        self.h = wrap(self.h + m.yaw_rate * dt)
        if m.heading is not None:
            self.h = wrap(self.h + self.heading_blend * wrap(m.heading - self.h))
        c, s = np.cos(self.h), np.sin(self.h)
        v = np.array([c * m.v_forward - s * m.v_left, s * m.v_forward + c * m.v_left])
        self.p = self.p + v * dt
        self.P = self.P + np.eye(2) * (self.drift ** 2 * dt) * (0.2 + min(1.0, float(np.linalg.norm(v))))   # grows with distance flown
        self.run += self.scale_drift * float(np.linalg.norm(v)) * dt
        self.z, self.t = m.z, m.t

    def _fold(self) -> None:
        """The along-path error joins the covariance before a fix weighs in."""
        if self.run:
            self.P = self.P + np.eye(2) * self.run ** 2
            self.run = 0.0

    def correct(self, fix: GpsFix) -> None:
        R = np.zeros((2, 2))
        np.fill_diagonal(R, fix.accuracy ** 2)     # eye * inf would warn on the off-diagonal zeros
        self.correct_xy(np.array([fix.x, fix.y]), R, gps=True)

    def correct_xy(self, xy: np.ndarray, R: np.ndarray, gps: bool = False) -> bool:
        """A position fix with its own covariance (GPS, or the dock light, beacon.py). One gate for both."""
        xy, R = np.asarray(xy, float), np.asarray(R, float)
        if xy.shape != (2,) or R.shape != (2, 2) or not (np.all(np.isfinite(xy)) and np.all(np.isfinite(R))):
            self.rejected += 1     # a non-finite fix is no fix: the gate below cannot refuse NaN, and one NaN pose never recovers
            return False
        scale = max(1.0, float(np.max(np.abs(R))))
        if abs(R[0, 1] - R[1, 0]) > 1e-9 * scale or float(np.linalg.eigvalsh((R + R.T) / 2)[0]) < -1e-9 * scale:
            self.rejected += 1     # not a covariance: an indefinite/asymmetric R makes the gate's quadratic form
            return False           # go negative, so a far fix is accepted and the update corrupts P
        P = self.P + np.eye(2) * self.run ** 2 if self.run else self.P
        r = xy - self.p
        S = P + R
        if float(r @ np.linalg.solve(S, r)) > self.gate ** 2 and np.trace(P) < np.trace(R) * 4:
            self.rejected += 1
            return False
        self._fold()
        K = self.P @ np.linalg.inv(S)
        self.p = self.p + K @ r
        self.P = (np.eye(2) - K) @ self.P
        if gps:
            self.fixes += 1
        return True

    def pose(self) -> Pose:
        return Pose(float(self.p[0]), float(self.p[1]), self.z, self.h, self.t, float(np.sqrt(np.trace(self.P) / 2 + self.run ** 2)))
