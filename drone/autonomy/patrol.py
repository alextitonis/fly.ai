"""Which ground to cover, in what order, and where it got to: so after a charge it carries on where it stopped."""
from __future__ import annotations

from abc import ABC, abstractmethod
import math

import numpy as np


class Route(ABC):
    @abstractmethod
    def goal(self) -> np.ndarray | None:
        """The current waypoint (home frame, m), or None when the route is done."""

    @abstractmethod
    def advance(self, here: np.ndarray, reach: float) -> None:
        """Move on to the next waypoint once within `reach` m of this one."""

    @property
    @abstractmethod
    def progress(self) -> float:
        """0..1 of the route flown."""


class Lawnmower(Route):
    """Back-and-forth rows over a rectangle, rows `swath` apart (the camera's footprint width, minus overlap).
    loop=True starts over when done, for a standing patrol."""

    def __init__(self, x0: float, y0: float, x1: float, y1: float, swath: float, loop: bool = True, step: float = 4.0):
        x0, y0, x1, y1 = float(x0), float(y0), float(x1), float(y1)
        swath, step = float(swath), float(step)
        if not all(math.isfinite(v) for v in (x0, y0, x1, y1, swath, step)):
            raise ValueError("Lawnmower coordinates, swath, and step must be finite")
        if swath <= 0 or step <= 0:
            raise ValueError(f"swath and step must be positive, got swath={swath!r}, step={step!r}")
        pts = []
        lo, hi = min(y0, y1), max(y0, y1)
        ys = np.arange(lo + swath / 2, hi, swath)
        if not len(ys):
            ys = np.array([(lo + hi) / 2])
        if len(ys) and ys[-1] + swath / 2 < hi - 1e-9:
            if len(ys) > 1 and (hi - lo - swath) / (len(ys) - 1) <= 1.125 * swath:
                ys = np.linspace(lo + swath / 2, hi - swath / 2, len(ys))
            else:
                ys = np.append(ys, hi - swath / 2)
        for i, y in enumerate(ys):
            if x0 == x1:
                xs = np.array([x0], dtype=float)
            else:
                xs = np.arange(x0, x1 + 1e-6, step) if x1 > x0 else np.arange(x0, x1 - 1e-6, -step)
                if abs(xs[-1] - x1) > 1e-6:
                    xs = np.append(xs, x1)
                else:
                    xs[-1] = x1
            if i % 2:
                xs = xs[::-1]
            pts += [np.array([x, y]) for x in xs]
        self.points = pts
        self.i = 0
        self.loop = loop
        self.laps = 0

    def goal(self) -> np.ndarray | None:
        return None if self.i >= len(self.points) else self.points[self.i]

    def advance(self, here: np.ndarray, reach: float) -> None:
        here_arr = np.asarray(here, dtype=float)
        if not (math.isfinite(float(reach)) and reach > 0 and np.all(np.isfinite(here_arr))):
            return
        g = self.goal()
        if g is not None and np.hypot(*(g - here_arr)) < reach:
            self.i += 1
            if self.i >= len(self.points) and self.loop:
                self.i, self.laps = 0, self.laps + 1

    @property
    def progress(self) -> float:
        return self.laps + self.i / len(self.points)

    def remaining_length(self, here: np.ndarray) -> float:
        g = self.goal()
        if g is None:
            return 0.0
        rest = self.points[self.i:]
        return float(np.hypot(*(g - here)) + sum(np.hypot(*(b - a)) for a, b in zip(rest, rest[1:])))
