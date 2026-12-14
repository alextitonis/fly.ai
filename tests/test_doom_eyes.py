import importlib.util
import math
import sys
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("doom_fly", Path(__file__).parent.parent / "doom" / "fly.py")
doom = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = doom
spec.loader.exec_module(doom)


def chase_at(bearing):
    fly = doom.Fly.__new__(doom.Fly)
    fly.p = dict(doom.DEFAULT)
    fly.prev_size = {}
    fly.drive_in = {f"{ch}{s}": 0.0 for ch in doom.SEE for s in "LR"}
    fly.see = {ch: {s: [] for s in "LR"} for ch in doom.SEE}
    fly.features([SimpleNamespace(bearing=bearing, size=0.0, key=1, shot=False)])
    return fly.drive_in["chaseL"], fly.drive_in["chaseR"]


def test_one_eye_gets_all_at_spread_radians_not_half():
    spread = doom.DEFAULT["spread"]
    chase = doom.DEFAULT["chase"]
    assert chase_at(-spread) == (chase, 0.0)
    left, right = chase_at(-spread / 2)
    assert math.isclose(left, chase * 0.75)
    assert math.isclose(right, chase * 0.25)
    assert chase_at(spread) == (0.0, chase)
    assert chase_at(0.0) == (chase / 2, chase / 2)
