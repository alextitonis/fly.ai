"""When to head home: enough charge to fly back from here, plus a reserve to find the pad and land."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass
class EnergyPolicy:
    flight_time: float          # s of flight on a full battery (Crazyflie ~420, a 5-inch quad ~900-1500)
    cruise: float               # m/s home
    reserve: float = 0.10       # of a full battery, always kept back for landing and the unexpected
    margin: float = 1.4         # x the straight-line time home: wind, detours, a missed pad
    resume_at: float = 0.95     # charge to this before going out again

    def __post_init__(self) -> None:
        if not (math.isfinite(self.flight_time) and self.flight_time > 0):
            raise ValueError(f"flight_time must be finite and positive, got {self.flight_time!r}")
        if not (math.isfinite(self.cruise) and self.cruise > 0):
            raise ValueError(f"cruise must be finite and positive, got {self.cruise!r}")
        if not (math.isfinite(self.reserve) and self.reserve >= 0):
            raise ValueError(f"reserve must be finite and non-negative, got {self.reserve!r}")
        if not (math.isfinite(self.margin) and self.margin >= 0):
            raise ValueError(f"margin must be finite and non-negative, got {self.margin!r}")
        if not (math.isfinite(self.resume_at) and self.resume_at >= 0):
            raise ValueError(f"resume_at must be finite and non-negative, got {self.resume_at!r}")

    def needed(self, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> float:
        """Battery fraction needed to get home from here and land. Uncertainty adds a search for the pad."""
        d, h, s = float(distance_home), float(height), float(sigma)
        if not (math.isfinite(d) and math.isfinite(h) and math.isfinite(s)):
            return math.inf
        seconds = self.margin * (max(0.0, d) + 2.0 * max(0.0, s)) / self.cruise + abs(h) / 0.5
        return self.reserve + seconds / self.flight_time

    def must_return(self, level: float, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> bool:
        lvl = float(level)
        if not math.isfinite(lvl):
            return True
        need = self.needed(distance_home, height, sigma)
        if not math.isfinite(need):
            return True
        return lvl <= need
