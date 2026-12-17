"""When to head home: enough charge to fly back from here, plus a reserve to find the pad and land."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class EnergyPolicy:
    flight_time: float          # s of flight on a full battery (Crazyflie ~420, a 5-inch quad ~900-1500)
    cruise: float               # m/s home
    reserve: float = 0.10       # of a full battery, always kept back for landing and the unexpected
    margin: float = 1.4         # x the straight-line time home: wind, detours, a missed pad
    resume_at: float = 0.95     # charge to this before going out again

    def needed(self, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> float:
        """Battery fraction needed to get home from here and land. Uncertainty adds a search for the pad.

        A non-finite reading or a misconfigured policy needs everything (inf), so the caller
        heads home instead of trusting a NaN comparison that always answers "stay out".
        Negative distance/height/sigma are clamped to zero: they cannot shrink the reserve.
        """
        values = (distance_home, height, sigma, self.flight_time, self.cruise, self.reserve, self.margin)
        if not all(math.isfinite(v) for v in values) or self.flight_time <= 0 or self.cruise <= 0 \
                or self.reserve < 0 or self.margin < 0:
            return math.inf
        seconds = self.margin * (max(0.0, distance_home) + 2 * max(0.0, sigma)) / self.cruise \
            + max(0.0, height) / 0.5
        return self.reserve + seconds / self.flight_time

    def must_return(self, level: float, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> bool:
        return math.isnan(level) or level <= self.needed(distance_home, height, sigma)
