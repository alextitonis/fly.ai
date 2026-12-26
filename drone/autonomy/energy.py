"""When to head home: enough charge to fly back from here, plus a reserve to find the pad and land."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EnergyPolicy:
    flight_time: float          # s of flight on a full battery (Crazyflie ~420, a 5-inch quad ~900-1500)
    cruise: float               # m/s home
    reserve: float = 0.10       # of a full battery, always kept back for landing and the unexpected
    margin: float = 1.4         # x the straight-line time home: wind, detours, a missed pad
    resume_at: float = 0.95     # charge to this before going out again

    def needed(self, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> float:
        """Battery fraction needed to get home from here and land. Uncertainty adds a search for the pad."""
        import math
        vals = (distance_home, height, sigma, self.flight_time, self.cruise, self.reserve, self.margin)
        if (any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vals)
                or distance_home < 0 or height < 0 or sigma < 0 or self.flight_time <= 0
                or self.cruise <= 0 or not 0 <= self.reserve <= 1 or self.margin <= 0):
            raise ValueError(f"needed needs finite non-negative distance/height/sigma and a sane policy, "
                             f"not {distance_home!r}, {height!r}, {sigma!r}, {self!r}")
        seconds = self.margin * (distance_home + 2 * sigma) / self.cruise + height / 0.5
        return self.reserve + seconds / self.flight_time

    def must_return(self, level: float, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> bool:
        import math
        if isinstance(level, bool) or not isinstance(level, (int, float)) or not math.isfinite(level) or not 0 <= level <= 1:
            raise ValueError(f"must_return needs a battery level in [0, 1], not {level!r}")
        return level <= self.needed(distance_home, height, sigma)
