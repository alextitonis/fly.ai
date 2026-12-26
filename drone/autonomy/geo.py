"""Latitude/longitude <-> the home frame (metres east, north, up of the dock). For real GPS; the sim works in metres already."""
from __future__ import annotations

import numpy as np

R_EARTH = 6_378_137.0   # m, WGS-84 equatorial radius


class HomeFrame:
    """Flat-earth (equirectangular) projection around home: under 1 cm of error per km for a patrol a few km across."""

    def __init__(self, lat: float, lon: float, alt: float = 0.0):
        self.lat0, self.lon0, self.alt0 = float(lat), float(lon), float(alt)
        self.k = np.cos(np.radians(self.lat0))

    def to_local(self, lat: float, lon: float, alt: float | None = None) -> tuple[float, float, float]:
        vals = (lat, lon) if alt is None else (lat, lon, alt)
        if (any(isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating))
                or not np.isfinite(v) for v in vals) or not -90 <= lat <= 90 or not -180 <= lon <= 180):
            raise ValueError(f"to_local needs lat in [-90, 90], lon in [-180, 180] and finite alt, not {lat!r}, {lon!r}, {alt!r}")
        x = np.radians(lon - self.lon0) * R_EARTH * self.k
        y = np.radians(lat - self.lat0) * R_EARTH
        return float(x), float(y), float((alt if alt is not None else self.alt0) - self.alt0)

    def to_latlon(self, x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        if (any(isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating))
                or not np.isfinite(v) for v in (x, y, z)) or abs(self.k) < 1e-9):
            raise ValueError(f"to_latlon needs finite local metres from a non-polar home, not {x!r}, {y!r}, {z!r}")
        lat = self.lat0 + np.degrees(y / R_EARTH)
        lon = self.lon0 + np.degrees(x / (R_EARTH * self.k))
        if not -90 <= lat <= 90 or not np.isfinite(lon):
            raise ValueError(f"to_latlon result is not a latitude, not {float(lat)!r}, {float(lon)!r}")
        return float(lat), float(lon), float(self.alt0 + z)
