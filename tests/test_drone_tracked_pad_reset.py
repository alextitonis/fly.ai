"""Regression tests for TrackedPad sighting memory across missed touchdowns and dockings."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))

from drone_fakes import FakeVehicle, make_mission, run_until  # noqa: E402

from autonomy.core import Pose
from autonomy.land import PadFinder, TrackedPad
from autonomy.mission import MissionConfig
from autonomy.patrol import Route


class _DoneRoute(Route):
    def goal(self) -> np.ndarray | None:
        return None

    def advance(self, here: np.ndarray, reach: float) -> None:
        pass

    @property
    def progress(self) -> float:
        return 1.0


class _DecoyUntilMissedThenClimbFinder(PadFinder):
    """On initial descent (before any missed touchdown), reports a false marker 0.9 m east of home
    down to 1.1 m and loses view below 1.1 m. After a missed touchdown, can only acquire the real
    pad at (0, 0) once the drone climbs above 2.0 m."""

    needs_frame = True

    def __init__(self, vehicle: FakeVehicle):
        self.v = vehicle
        self.reacquired = False

    def find(self, frame, pose, camera):
        if frame is None:
            return None
        if len(self.v.land_calls) == 0:
            if self.v.z < 0.7:
                return None  # marker lost in the last metre; TrackedPad holds the last sighting
            target = np.array([0.9, 0.0])  # outside FakeDock's 0.5 m contact radius
        else:
            if self.v.z >= 2.0:
                self.reacquired = True
            if not self.reacquired:
                return None
            target = np.array([0.0, 0.0])
        d = target - np.array([self.v.x, self.v.y])
        c, s = np.cos(self.v.heading), np.sin(self.v.heading)
        return np.array([c * d[0] + s * d[1], -s * d[0] + c * d[1]])


def test_missed_touchdown_clears_tracked_pad_so_mission_climbs_and_reacquires() -> None:
    """After a missed touchdown under TrackedPad, stale seen_at must be cleared instead of pulling
    the drone repeatedly back onto the missed spot during hold_low."""
    m, v, _, dock = make_mission(
        route=_DoneRoute(),
        cfg=MissionConfig(height=3.0, search_height=4.0),
    )
    orig_take_off = v.take_off

    def realistic_take_off(height: float) -> None:
        orig_take_off(min(0.3, height))

    v.take_off = realistic_take_off
    inner = _DecoyUntilMissedThenClimbFinder(v)
    tracked = TrackedPad(inner, hold=0.5, hold_low=4.0, low=1.2)
    m.pad = tracked

    assert run_until(m, lambda ms: ms.log.charges == 1, max_ticks=3000)
    assert dock.docked()
    assert m.log.landings_missed == 1
    assert tracked.seen_at is None


def test_tracked_pad_reset_drops_held_sighting_within_hold_window() -> None:
    class _ToggleFinder(PadFinder):
        def __init__(self):
            self.off = np.array([0.4, -0.2])

        def find(self, frame, pose, camera):
            return self.off

    inner = _ToggleFinder()
    tp = TrackedPad(inner, hold=0.5, hold_low=4.0, low=1.2)
    p0 = Pose(1.0, 2.0, 0.8, 0.0, 10.0)
    assert np.allclose(tp.find(None, p0, None), [0.4, -0.2])
    inner.off = None
    assert tp.find(None, Pose(1.0, 2.0, 0.8, 0.0, 11.0), None) is not None
    tp.reset()
    assert tp.find(None, Pose(1.0, 2.0, 0.8, 0.0, 11.0), None) is None
