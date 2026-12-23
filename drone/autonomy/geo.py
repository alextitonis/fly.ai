"""Latitude/longitude <-> the home frame (metres east, north, up of the dock). For real GPS; the sim works in metres already."""
from __future__ import annotations

import math

import numpy as np

R_EARTH = 6_378_137.0   # m, WGS-84 equatorial radius


def _wrap_lon(lon: float) -> float:
    """Longitude in [-180, 180): the antimeridian is a spelling change, not a 40,000 km jump."""
    return (lon + 180.0) % 360.0 - 180.0


class HomeFrame:
    """Flat-earth (equirectangular) projection around home: under 1 cm of error per km for a patrol a few km across."""

    def __init__(self, lat: float, lon: float, alt: float = 0.0):
        if not all(math.isfinite(v) for v in (lat, lon, alt)) or not -90.0 <= lat <= 90.0:
            raise ValueError(f"home must be a finite latitude in [-90, 90] and a finite longitude/altitude, got lat={lat!r} lon={lon!r} alt={alt!r}")
        self.lat0, self.lon0, self.alt0 = float(lat), _wrap_lon(float(lon)), float(alt)
        self.k = np.cos(np.radians(self.lat0))

    def to_local(self, lat: float, lon: float, alt: float | None = None) -> tuple[float, float, float]:
        if not all(math.isfinite(v) for v in (lat, lon)) or not -90.0 <= lat <= 90.0 or (alt is not None and not math.isfinite(alt)):
            raise ValueError(f"fix must be a finite latitude in [-90, 90] and a finite longitude/altitude, got lat={lat!r} lon={lon!r} alt={alt!r}")
        x = np.radians(_wrap_lon(lon - self.lon0)) * R_EARTH * self.k
        y = np.radians(lat - self.lat0) * R_EARTH
        return float(x), float(y), float((alt if alt is not None else self.alt0) - self.alt0)

    def to_latlon(self, x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        if not all(math.isfinite(v) for v in (x, y, z)):
            raise ValueError(f"local point must be finite, got x={x!r} y={y!r} z={z!r}")
        lat = self.lat0 + np.degrees(y / R_EARTH)
        lon = _wrap_lon(self.lon0 + np.degrees(x / (R_EARTH * self.k)))
        return float(lat), float(lon), float(self.alt0 + z)
