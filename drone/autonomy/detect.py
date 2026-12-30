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


def ground_point(pose: Pose, camera: Camera, u: float = 0.0, v: float = 0.0, *, aspect: float = 4 / 3) -> np.ndarray:
    """Where a pixel's ray meets flat ground. u, v: -1..1 across and down the picture from its centre.
    Pixels are square and aspect is the frame width divided by its height.
    Height is above ground, so over trees it's rough; good enough to send someone to look."""
    half_width = np.tan(camera.hfov / 2)                     # image plane at unit depth
    row = v * half_width / aspect
    down = max(camera.pitch + np.arctan(row), np.radians(5))
    depth = pose.z / (np.hypot(1.0, row) * np.sin(down))    # distance along the optical axis
    ahead = pose.z / np.tan(down)
    side = -u * half_width * depth                           # picture right is negative left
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
        self.n += 1
        if frame is None or camera is None or self.n % self.every:
            return []
        self.scores = deque(((t, s) for t, s in self.scores if pose.t - t <= self.max_gap),
                            maxlen=self.scores.maxlen)
        self.scores.append((pose.t, float(self.eye.score([frame])[0])))
        mean = float(np.mean([s for _, s in self.scores]))
        if len(self.scores) < self.scores.maxlen or mean < self.cutoff:
            return []
        p = ground_point(pose, camera, 0.0, 0.33, aspect=frame.shape[1] / frame.shape[0])
        return [Detection("fire", float(p[0]), float(p[1]), mean, pose.t, "smoke.py")]
