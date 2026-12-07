"""Regression tests for drone/swipe.py (issue #251)."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def swipe_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    # Stub heavy optional runtime deps (mujoco, cv2, brainview, sim, gestures, reflex)
    for name in ("cv2", "mujoco", "brainview", "sim", "reflex"):
        if name not in sys.modules:
            mod = types.ModuleType(name)
            if name == "brainview":
                mod.BrainView = object  # type: ignore[attr-defined]
            elif name == "sim":
                mod.CRUISE = 1.0  # type: ignore[attr-defined]
                mod.DroneSim = object  # type: ignore[attr-defined]
            elif name == "reflex":
                mod.DEAD = 0.0  # type: ignore[attr-defined]
                mod.OFFSET = 0.0  # type: ignore[attr-defined]
                mod.TYPES = ()  # type: ignore[attr-defined]
            monkeypatch.setitem(sys.modules, name, mod)
    if "gestures" not in sys.modules:
        g = types.ModuleType("gestures")
        g.FPS = 25  # type: ignore[attr-defined]
        g.FRAMES = 30  # type: ignore[attr-defined]
        g.STEPS_PER_FRAME = 2  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "gestures", g)
    sys.modules.pop("swipe", None)
    return importlib.import_module("swipe")


def test_script_includes_trailing_still_so_last_swipe_is_counted(swipe_mod) -> None:
    labels = swipe_mod.script(12, 4041)
    assert labels[-1] == "still"
    assert labels.count("swipe left") == 12
    assert labels.count("swipe right") == 12
    assert len(labels) == 2 * 24 + 1

    # Simulate exact timing loop from swipe.main() to confirm all 24 swipes settle
    fps = swipe_mod.g.FPS
    frames_per_clip = swipe_mod.g.FRAMES
    steps_per_frame = swipe_mod.g.STEPS_PER_FRAME
    dt_step = 1.0 / (fps * steps_per_frame)

    t = 0.0
    pending: list[dict[str, float]] = []
    counted: list[int] = []
    for label in labels:
        if label.startswith("swipe"):
            pending.append({
                "want": 1 if label == "swipe left" else -1,
                "until": t + frames_per_clip / fps + swipe_mod.AFTER / fps,
            })
        for _ in range(frames_per_clip * steps_per_frame):
            t += dt_step
            for p in [p for p in pending if t >= p["until"]]:
                counted.append(int(p["want"]))
                pending.remove(p)

    assert pending == []
    assert len(counted) == 24
    assert counted.count(1) == 12
    assert counted.count(-1) == 12
