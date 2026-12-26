"""What is down there? Detectors turn a camera picture (plus where the drone is) into finds with a position on the ground.

All detectors here are ours, not the connectome's. Real ones:
  SmokeDetector   smoke.py's model (MobileNet V3 small + a trained readout), held-out test passed 11-02 on real aerial clips
  people/animals  not built yet: same pattern (small pretrained network + readout, or a stock detector), tested on held-out
                  aerial clips with whole shoots kept on one side, as smoke.py was
The simulator's stand-in (sim_backend.SimTruthDetector) reads the world's own list of things, so a flight shows the
behaviour around detection, never that detection works.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque

import numpy as np

from .core import Camera, Detection, Pose


class Detector(ABC):
    kind: str = "thing"

    @abstractmethod
    def detect(self, frame: np.ndarray | None, pose: Pose, camera: Camera | None) -> list[Detection]: ...


def ground_point(pose: Pose, camera: Camera, u: float = 0.0, v: float = 0.0) -> np.ndarray:
    """Where a pixel's ray meets flat ground. u, v: -1..1 across and down the picture from its centre.
    Height is above ground, so over trees it's rough; good enough to send someone to look."""
    vfov = camera.hfov * 0.75
    down = camera.pitch + v * vfov / 2                       # radians below the horizon
    down = max(down, np.radians(5))
    ahead = pose.z / np.tan(down)                            # metres ahead along the camera's direction
    side = -u * np.hypot(ahead, pose.z) * np.tan(camera.hfov / 2)   # + u = right of picture = right of the drone
    c, s = np.cos(pose.heading), np.sin(pose.heading)
    return np.array([pose.x + c * ahead - s * side, pose.y + s * ahead + c * side])


class SmokeDetector(Detector):
    """smoke.py on the forward-tilted camera. A call needs the mean score over the last `looks` frames to reach the cutoff,
    as in smoke.py's tests. Where: the middle of the lower picture, projected to the ground.
    Scores are kept with their pose time, and any older than `max_gap` are dropped when a new look lands: Mission.tick
    only calls detectors in PATROL/RETURN, so without this the window survives return/land/charge and old frames at one
    place could confirm a fire at a new place on the next sortie. Nominal look spacing is `every` ticks x 0.02 s = 0.5 s,
    so six looks span 2.5 s and the 10 s default is four times that span."""
    kind = "fire"

    def __init__(self, looks: int = 6, cutoff: float | None = None, every: int = 25, max_gap: float = 10.0):
        import math
        if (isinstance(looks, bool) or not isinstance(looks, int) or looks < 1
                or isinstance(every, bool) or not isinstance(every, int) or every < 1
                or (cutoff is not None and (isinstance(cutoff, bool)
                    or not isinstance(cutoff, (int, float)) or not math.isfinite(cutoff)
                    or not 0 <= cutoff <= 1))
                or isinstance(max_gap, bool) or not isinstance(max_gap, (int, float))
                or not math.isfinite(max_gap) or max_gap <= 0):
            raise ValueError(f"SmokeDetector needs integer looks/every >= 1, cutoff in [0, 1] and "
                             f"max_gap > 0, not {looks!r}, {cutoff!r}, {every!r}, {max_gap!r}")
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import smoke
        self.eye = smoke.SmokeEye()
        self.cutoff = smoke.CUTOFF if cutoff is None else cutoff
        self.scores: deque = deque(maxlen=looks)            # (pose.t, score) pairs, oldest first
        self.max_gap = max_gap                              # s: a look older than this is stale, not evidence
        self.every, self.n = every, 0                        # ticks between looks: the network takes ~30-60 ms a picture on a CPU

    def detect(self, frame, pose, camera):
        if frame is None or camera is None:
            return []
        import math
        vals = [getattr(pose, a, None) for a in ("t", "x", "y", "z", "heading")]
        vals += [getattr(camera, a, None) for a in ("hfov", "pitch")]
        if (any(isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating))
                or not math.isfinite(v) for v in vals)
                or not isinstance(frame, np.ndarray) or frame.size == 0 or frame.dtype == bool
                or frame.dtype.kind not in "fiu" or not np.all(np.isfinite(frame.astype(float)))):
            raise ValueError(f"SmokeDetector.detect needs a finite pose/camera and a numeric frame, "
                             f"not {pose!r}, {camera!r}, {getattr(frame, 'shape', frame)!r}")
        self.n += 1
        if self.n % self.every:
            return []
        self.scores = deque(((t, s) for t, s in self.scores if pose.t - t <= self.max_gap),
                            maxlen=self.scores.maxlen)
        _score = float(self.eye.score([frame])[0])
        if not math.isfinite(_score) or not 0 <= _score <= 1:
            raise ValueError(f"SmokeDetector eye score must be in [0, 1], not {_score!r}")
        self.scores.append((pose.t, _score))
        mean = float(np.mean([s for _, s in self.scores]))
        if len(self.scores) < self.scores.maxlen or mean < self.cutoff:
            return []
        p = ground_point(pose, camera, 0.0, 0.33)
        return [Detection("fire", float(p[0]), float(p[1]), mean, pose.t, "smoke.py")]
