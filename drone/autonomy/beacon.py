"""A light on the dock, seen from far off: the way home when the position estimate has drifted (ours).

Test 3 (11-05) failed without GPS because the drone's idea of home was further off than the down camera sees from 12 m, so it
searched for the pad until the battery was flat. The pad's marker reads only from right above it; a bright light on a short
mast reads from across the patrol area. A forward camera tilted down sees it as a bright point:

    bearing     left/right of the nose (radians, + = left)
    depression  below the horizon (radians); with the drone's height over the light that gives the range

The drone knows where the light is (it's on its own dock), so one sighting is a position fix: home minus range along
heading + bearing. Heading comes from the localizer (magnetometer, which has its own offset), so the fix's sideways error
grows with range, and the localizer weighs it that way.

Real hardware: a high-power LED strobe (or IR, with an IR-pass camera) on the dock, blinking at a known rate so it can be
told from sun glints; the detector is a bright-blob finder on the forward camera that keeps only blobs blinking at that
rate. The sim's SimBeacon is a stand-in that reads the world's geometry with noise, misses and a range limit.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


@dataclass
class Sighting:
    bearing: float           # rad, + = left of the nose
    depression: float        # rad below the horizon
    t: float


class Beacon(ABC):
    mast: float = 1.0        # m: the light's height above the pad

    @abstractmethod
    def read(self) -> Sighting | None:
        """The newest sighting, or None (not in view, not a new frame, lost in glare)."""


def fix_from(s: Sighting, x_heading: float, z: float, home: np.ndarray, mast: float, bearing_sd: float, depression_sd: float,
             heading_sd: float) -> tuple[np.ndarray, np.ndarray] | None:
    """Position (home frame) and its 2 x 2 covariance from one sighting, or None if the geometry is useless."""
    dz = z - mast
    # A sighting past the vertical (or a NaN reading) is useless geometry:
    # past pi/2 the tangent is negative, so the range comes out negative and
    # the fix is mirrored to the opposite side of home with plausible
    # covariance -- and when the estimate is already lost, correct_xy's gate
    # is bypassed, so the mirrored fix can be accepted. A NaN depression,
    # bearing or height likewise slips past the old checks and returns a NaN
    # fix. The caller (mission.py) already handles None.
    if (not np.isfinite(dz) or dz < 1.0 or not np.isfinite(s.depression)
            or s.depression < np.radians(2) or s.depression >= np.pi / 2
            or not np.isfinite(s.bearing)):
        return None
    rng = dz / np.tan(s.depression)
    a = x_heading + s.bearing                                 # direction from the drone to the light
    u = np.array([np.cos(a), np.sin(a)])
    n = np.array([-u[1], u[0]])
    xy = home - rng * u
    radial = dz / np.sin(s.depression) ** 2 * depression_sd + 0.05 * rng      # range error: depression noise + height error
    side = rng * np.hypot(bearing_sd, heading_sd)
    R = radial ** 2 * np.outer(u, u) + side ** 2 * np.outer(n, n)
    return xy, R
