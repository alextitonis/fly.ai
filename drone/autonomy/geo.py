"""Latitude/longitude <-> the home frame (metres east, north, up of the dock). For real GPS; the sim works in metres already."""
from __future__ import annotations

import numpy as np

R_EARTH = 6_378_137.0   # m, WGS-84 equatorial radius
F_EARTH = 1 / 298.257223563   # WGS-84 flattening
E2_EARTH = F_EARTH * (2 - F_EARTH)   # first eccentricity squared


class HomeFrame:
    """Flat-earth (equirectangular) projection around home: under 1 cm of error per km for a patrol a few km across.

    Metres per radian of latitude is the meridional radius M at home's latitude, and of longitude the
    prime-vertical radius N there times cos(latitude): the ellipsoid is flattened, so a degree of latitude
    is 110.6 km at the equator, not the equatorial 111.3 km the single radius R_EARTH would give."""

    def __init__(self, lat: float, lon: float, alt: float = 0.0):
        self.lat0, self.lon0, self.alt0 = float(lat), float(lon), float(alt)
        s = np.sin(np.radians(self.lat0))
        self.k = np.cos(np.radians(self.lat0))
        self.m = R_EARTH * (1 - E2_EARTH) / (1 - E2_EARTH * s * s) ** 1.5   # meridional radius at home
        self.n = R_EARTH / np.sqrt(1 - E2_EARTH * s * s)                    # prime-vertical radius at home

    def to_local(self, lat: float, lon: float, alt: float | None = None) -> tuple[float, float, float]:
        x = np.radians(lon - self.lon0) * self.n * self.k
        y = np.radians(lat - self.lat0) * self.m
        return float(x), float(y), float((alt if alt is not None else self.alt0) - self.alt0)

    def to_latlon(self, x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        lat = self.lat0 + np.degrees(y / self.m)
        lon = self.lon0 + np.degrees(x / (self.n * self.k))
        return float(lat), float(lon), float(self.alt0 + z)
