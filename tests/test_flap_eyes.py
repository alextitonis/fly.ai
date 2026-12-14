import importlib.util
import math
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("flap_fly", Path(__file__).parent.parent / "flap" / "fly.py")
flap = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = flap
spec.loader.exec_module(flap)


def eyes_at(bearing):
    fly = flap.Fly.__new__(flap.Fly)
    fly.p = dict(flap.DEFAULT)
    view = flap.View(bird_x=0.0, bird_y=100.0 * math.tan(bearing), gap_y=0.0, gap_dx=100.0,
                     gap_h=90.0, alive=True, score=0)
    return fly.eyes(view)


def test_one_eye_gets_all_at_spread_radians_not_half():
    spread = flap.DEFAULT["spread"]
    volts = flap.DEFAULT["volts"]
    assert eyes_at(spread) == (volts, 0.0)
    left, right = eyes_at(spread / 2)
    assert math.isclose(left, volts * 0.75)
    assert math.isclose(right, volts * 0.25)
    assert eyes_at(-spread) == (0.0, volts)
    assert eyes_at(0.0) == (volts / 2, volts / 2)
