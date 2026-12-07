"""Regression tests for drone/light.py (issue #252)."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def light_mod(monkeypatch: pytest.MonkeyPatch):
    if str(DRONE_DIR) not in sys.path:
        monkeypatch.syspath_prepend(str(DRONE_DIR))
    for name in ("cv2", "mujoco", "forest"):
        if name not in sys.modules:
            mod = types.ModuleType(name)
            if name == "forest":
                mod.ForestSim = object  # type: ignore[attr-defined]
            monkeypatch.setitem(sys.modules, name, mod)
    sys.modules.pop("light", None)
    return importlib.import_module("light")


def test_place_led_stays_above_ground_and_in_frame_across_all_distances(light_mod) -> None:
    rng = np.random.default_rng(9701)
    for d in (*light_mod.DISTANCES, 100.0):
        for _ in range(500):
            az, el, here, led = light_mod.place_led(rng, d)
            assert led[2] >= light_mod.MIN_LED_HEIGHT - 1e-9, f"LED buried at d={d}: z={led[2]}"
            delta = led - here
            assert np.isclose(np.linalg.norm(delta), d, rtol=1e-6)
            e2 = float(np.degrees(np.arcsin(np.clip(delta[2] / d, -1.0, 1.0))))
            off_el = e2 - el
            assert -22.0 - 1e-9 <= off_el <= 22.0 + 1e-9, f"off_el out of frame at d={d}: {off_el}"
            assert -25.0 - 1e-9 <= el <= -5.0 + 1e-9
            assert 0.0 <= az <= 360.0
