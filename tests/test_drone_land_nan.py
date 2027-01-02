import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))
import numpy as np
from autonomy.core import Pose
from autonomy.land import Lander

def test_nan_offset_falls_back():
    pose = Pose(0.0, 0.0, 0.1, 0.0, 0.0)
    cmd, touch = Lander().command(np.array([float("nan"), 0.0]), pose, np.array([0.1, 0.0]))
    assert np.isfinite([cmd.forward, cmd.climb, cmd.yaw_rate]).all() and not touch
    cmd, touch = Lander().command(np.array([float("inf"), 0.0]), pose, np.array([float("nan"), 0.0]))
    assert (cmd.forward, cmd.climb, cmd.yaw_rate) == (0.0, 0.0, 0.0) and not touch
    cmd, touch = Lander().command(np.array([0.01, 0.0]), pose, np.array([9.0, 9.0]))
    assert touch   # a real centred sighting still touches down
