import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))
import numpy as np
from autonomy.beacon import Sighting, fix_from

def _fix(depression, bearing=0.0, z=6.0):
    return fix_from(Sighting(bearing, depression, 0.0), 0.0, z, np.zeros(2), 1.0, 0.03, 0.02, 0.1)

def test_useless_geometry_is_no_fix():
    assert _fix(np.radians(30)) is not None
    assert _fix(np.pi / 2) is None
    assert _fix(np.radians(120)) is None
    assert _fix(float("nan")) is None
    assert _fix(np.radians(30), bearing=float("nan")) is None
    assert _fix(np.radians(30), z=float("inf")) is None
