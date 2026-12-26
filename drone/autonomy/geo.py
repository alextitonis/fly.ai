"""Latitude/longitude <-> the home frame (metres east, north, up of the dock). For real GPS; the sim works in metres already."""
from __future__ import annotations

import numpy as np

R_EARTH = 6_378_137.0   # m, WGS-84 equatorial radius


class HomeFrame:
    """Flat-earth (equirectangular) projection around home: under 1 cm of error per km for a patrol a few km across."""

    def __init__(self, lat: float, lon: float, alt: float = 0.0):
        self.lat0, self.lon0, self.alt0 = float(lat), float(lon), float(alt)
        if not np.all(np.isfinite([self.lat0, self.lon0, self.alt0])) or not -89.0 < self.lat0 < 89.0 \
                or not -180.0 <= self.lon0 <= 180.0:
            raise ValueError("home must be finite, |lat| < 89 and |lon| <= 180")
        self.k = np.cos(np.radians(self.lat0))

    def to_local(self, lat: float, lon: float, alt: float | None = None) -> tuple[float, float, float]:
        if not np.all(np.isfinite([lat, lon, self.alt0 if alt is None else alt])) or not -90.0 <= lat <= 90.0 \
                or not -180.0 <= lon <= 180.0:
            raise ValueError("point must be finite, |lat| <= 90 and |lon| <= 180")
        x = np.radians(lon - self.lon0) * R_EARTH * self.k
        y = np.radians(lat - self.lat0) * R_EARTH
        return float(x), float(y), float((alt if alt is not None else self.alt0) - self.alt0)

    def to_latlon(self, x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        lat = self.lat0 + np.degrees(y / R_EARTH)
        lon = self.lon0 + np.degrees(x / (R_EARTH * self.k))
        return float(lat), float(lon), float(self.alt0 + z)
