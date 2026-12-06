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

    def __post_init__(self) -> None:
        # A non-positive cruise makes needed() decrease with distance (an
        # unvalidated --speed typo in run_sim/run_px4: cruise -1.2 gives
        # needed(100 m) = -0.33), so the further from home, the less battery
        # it thinks it needs. Fail at construction instead of flying on
        # nonsense numbers.
        if not math.isfinite(self.flight_time) or self.flight_time <= 0:
            raise ValueError("flight_time must be finite and positive")
        if not math.isfinite(self.cruise) or self.cruise <= 0:
            raise ValueError("cruise must be finite and positive")

    def needed(self, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> float:
        """Battery fraction needed to get home from here and land. Uncertainty adds a search for the pad."""
        if not (math.isfinite(distance_home) and math.isfinite(height) and math.isfinite(sigma)):
            return float("nan")
        distance_home = max(0.0, distance_home)
        height = max(0.0, height)
        sigma = max(0.0, sigma)
        seconds = self.margin * (distance_home + 2 * sigma) / self.cruise + height / 0.5
        return self.reserve + seconds / self.flight_time

    def must_return(self, level: float, distance_home: float, height: float = 0.0, sigma: float = 0.0) -> bool:
        # A broken or unknown reading fails safe toward home: every comparison
        # with NaN is False, so without this a NaN battery level reads as
        # "plenty of charge, stay out" -- must_return is False at any
        # distance, and the emergency guard in mission.py is False too, so
        # neither return-home nor emergency landing ever fires.
        needed = self.needed(distance_home, height, sigma)
        if not math.isfinite(level) or not math.isfinite(needed):
            return True
        return level <= needed
