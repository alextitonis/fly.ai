"""An unknown reflex signal or a missing gesture class must not turn the fly or poison the score with NaN."""
import importlib.util
import json
import math
import sys
import types
from pathlib import Path

import numpy as np


def _load_reflex():
    # reflex.py imports cv2, gestures and the brain at module level; says()/score() need none of them.
    for name in ("cv2", "gestures", "flybrain"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["gestures"].GESTURES = ["swipe left", "swipe right", "still"]
    sys.modules["gestures"].STEPS_PER_FRAME = 1
    if not hasattr(sys.modules["flybrain"], "FlyBrain"):
        sys.modules["flybrain"].FlyBrain = object
    path = Path(__file__).resolve().parent.parent / "drone" / "reflex.py"
    spec = importlib.util.spec_from_file_location("reflex_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


reflex = _load_reflex()


def test_unknown_signal_goes_straight():
    got = reflex.says(np.array([np.inf, -np.inf, np.nan, 10.0, -10.0, 0.0]))
    assert got == ["straight", "straight", "straight", "right", "left", "straight"]


def test_missing_gesture_class_scores_zero_not_nan():
    out = reflex.score(np.array([10.0, 10.0]), np.array([1, 1]))  # only swipe right present
    assert out["turns_right_way"] == 1.0
    assert out["still_turns"] == 0.0
    assert out["by_gesture"]["swipe left"] == {"right": 0.0, "left": 0.0, "signal": 0.0}
    assert out["by_gesture"]["still"] == {"right": 0.0, "left": 0.0, "signal": 0.0}
    assert "NaN" not in json.dumps(out)


def test_unknown_label_and_signal_do_not_poison_score():
    out = reflex.score(np.array([np.nan, np.inf, 10.0, -10.0, 0.0]), np.array([99, 1, 1, 0, 2]))
    assert out["turns_right_way"] == round(2 / 3, 3)  # inf swipe-right goes straight, the real swipes turn
    assert out["still_turns"] == 0.0
    assert out["by_gesture"]["swipe right"]["signal"] == 10.0  # inf excluded from the mean
    assert all(math.isfinite(v) for row in out["by_gesture"].values() for v in row.values())


def test_ordinary_score_unchanged():
    sig = np.array([-10.0, 10.0, 0.0, 10.0])
    y = np.array([0, 1, 2, 2])
    out = reflex.score(sig, y)
    assert out["turns_right_way"] == 1.0
    assert out["still_turns"] == 0.5
    assert out["by_gesture"]["swipe left"] == {"right": 0.0, "left": 1.0, "signal": -10.0}
