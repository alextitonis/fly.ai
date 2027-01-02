import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))
import numpy as np
from autonomy.core import GpsFix
from autonomy.localize import FusedLocalizer

def test_nonfinite_fix_is_rejected_not_absorbed():
    loc = FusedLocalizer(1.0, 2.0, 0.0)
    assert not loc.correct_xy(np.array([float("nan"), 2.0]), np.eye(2))
    assert not loc.correct_xy(np.array([1.0, 2.0]), np.eye(2) * float("inf"))
    loc.correct(GpsFix(float("nan"), 2.0, 6.0, 1.0, 0.0))
    pose = loc.pose()
    assert (pose.x, pose.y) == (1.0, 2.0) and np.isfinite(pose.sigma) and loc.rejected == 3 and loc.fixes == 0
    assert loc.correct_xy(np.array([1.5, 2.0]), np.eye(2))   # a real fix still lands
