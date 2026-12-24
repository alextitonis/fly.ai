"""An unknown chirp bearing or distance must be silence, not NaN volts on both ears."""
import importlib.util
import math
import sys
import types
from pathlib import Path


def _load_chirp():
    # chirp.py imports the brain, pilot and simulator at module level; mics() needs none of them.
    for name in ("flybrain", "flytalk", "hear", "pilot", "sim"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["flybrain"].FlyBrain = getattr(sys.modules["flybrain"], "FlyBrain", object)
    sys.modules["flytalk"].rewire = getattr(sys.modules["flytalk"], "rewire", lambda *a, **k: None)
    for attr in ("STOP_SPIKES", "ear", "rolling"):
        setattr(sys.modules["hear"], attr, getattr(sys.modules["hear"], attr, 0))
    for attr in ("CAP", "ESCAPE_SPIKES", "ESCAPE_WINDOW", "GROUPS", "WINDOW"):
        setattr(sys.modules["pilot"], attr, getattr(sys.modules["pilot"], attr, 0))
    sys.modules["pilot"].Pilot = getattr(sys.modules["pilot"], "Pilot", object)
    sys.modules["sim"].ARENA = getattr(sys.modules["sim"], "ARENA", 0)
    sys.modules["sim"].DroneSim = getattr(sys.modules["sim"], "DroneSim", object)
    path = Path(__file__).resolve().parent.parent / "drone" / "chirp.py"
    spec = importlib.util.spec_from_file_location("chirp_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


chirp = _load_chirp()


def test_unknown_bearing_is_silence():
    for bearing in (math.nan, math.inf, -math.inf):
        assert chirp.mics(bearing, 2.0) == (0.0, 0.0)


def test_unknown_or_negative_distance_is_silence():
    for distance in (math.nan, math.inf, -math.inf, -1.0):
        assert chirp.mics(0.5, distance) == (0.0, 0.0)


def test_ordinary_mics_unchanged():
    left, right = chirp.mics(math.pi / 2, 2.0)      # speaker hard left, 2 m: all of it on the left ear
    assert (left, right) == (0.5, 0.0)
    left, right = chirp.mics(0.0, 1.0)              # dead ahead at 1 m: LOUD split evenly
    assert (left, right) == (0.5, 0.5)
    left, right = chirp.mics(0.0, 0.0)              # nearer than the clamp stays at the clamp, not infinite
    assert (left, right) == (5.0, 5.0)
