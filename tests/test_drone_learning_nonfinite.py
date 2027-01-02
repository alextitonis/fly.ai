import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))
import numpy as np
import learning

def test_nonfinite_trial_does_not_poison_weights():
    learning.reset()
    counts = np.array([[4.0, 3.0, 0.0]], np.float32)
    learning.value([0], counts, 3)
    learning.learn([0], [1.0], 3)
    w = learning.of(0, 3)["w"].copy()
    assert (w > 0).any()
    learning.value([0], counts, 3)
    learning.learn([0], [float("nan")], 3)
    np.testing.assert_array_equal(learning.of(0, 3)["w"], w)
    assert learning.value([0], np.array([[float("inf"), 0.0, 0.0]], np.float32), 3)[0] == 0.0
    assert learning.of(0, 3)["elig"] is None
    learning.learn([0], [-1.0], 3)
    np.testing.assert_array_equal(learning.of(0, 3)["w"], w)
    assert float(learning.value([0], counts, 3)[0]) > 0.0
