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

        A non-finite or negative distance, height, sigma, reserve or margin is not a cheap trip
        home: it is an unknown one, so it needs everything (inf). NaN used to
        flow through the arithmetic and every comparison against it read
        False, so must_return said stay out on a NaN pose."""
        if not all(math.isfinite(v) for v in (distance_home, height, sigma, self.flight_time, self.cruise, self.reserve, self.margin)) \
                or min(distance_home, height, sigma) < 0 or self.flight_time <= 0 or self.cruise <= 0 \
                or self.reserve < 0 or self.margin < 0:
            return math.inf
        seconds = self.margin * (distance_home + 2 * sigma) / self.cruise + height / 0.5
        return self.reserve + seconds / self.flight_time

    def must_return(self, level: float, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> bool:
        # An unknown charge is not a full one: NaN <= needed is False.
        return not math.isfinite(level) or level <= self.needed(distance_home, height, sigma)
