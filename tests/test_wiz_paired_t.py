"""wiz screens: a paired t over flies when every fly moved by exactly the same amount."""
import importlib.util
import math
import sys
import types
from pathlib import Path

import numpy as np

# probe.py only needs FlyBrain for its type hints / main(); the statistic is pure
sys.modules.setdefault("flybrain", types.SimpleNamespace(FlyBrain=object))
_spec = importlib.util.spec_from_file_location(
    "wiz_probe", Path(__file__).resolve().parent.parent / "wiz" / "probe.py")
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)


def test_identical_deltas_are_not_t_zero():
    # one descending neuron per side, counts are whole Hz: all 8 flies up exactly 5 Hz
    assert probe.paired_t(np.full(8, 5.0)) == math.inf
    assert probe.paired_t(np.full(8, -5.0)) == -math.inf
    assert probe.paired_t(np.zeros(8)) == 0.0


def test_ordinary_deltas_keep_the_usual_t():
    d = np.array([1.0, 2.0, 3.0, 4.0])
    assert probe.paired_t(d) == d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
