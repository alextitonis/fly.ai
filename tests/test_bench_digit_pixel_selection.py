"""Digit pixel selection must use the same training split as the readout."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import bench_reservoir as bench


def test_held_out_pixel_cannot_displace_a_training_pixel(monkeypatch, make_brain):
    # One ORN channel. Pixel 0 varies a little throughout the data. Pixel 1
    # varies only on image 2, held out on seed 0 but used to train on seed 1.
    images = np.zeros((40, 64))
    images[:, 0] = 1 + np.arange(40) % 2
    images[:, 1] = 4
    images[2, 1] = 16
    order = np.random.default_rng(1234).permutation(40)
    digits = SimpleNamespace(data=images[np.argsort(order)],
                             target=np.repeat(np.arange(10), 4)[np.argsort(order)])
    monkeypatch.setitem(sys.modules, "sklearn.datasets", SimpleNamespace(load_digits=lambda: digits))
    monkeypatch.setattr(sys, "argv", ["bench_reservoir.py", "--tasks", "digits", "--seeds", "2"])

    brain = make_brain(noise=False)
    brain.cell_type[22] = "ORN_test"
    monkeypatch.setattr(brain, "step", lambda: None)
    monkeypatch.setattr(bench, "FlyBrain", lambda **kwargs: brain)
    monkeypatch.setattr(bench, "control_wirings", lambda W, seed: dict.fromkeys(bench.NETWORKS, W))

    drives, trained_on_outlier = [], []

    def record_input(brain, steps, encode, trace):
        drives.append(encode(0)[0][1])
        # Return the image index so the readout can identify training rows.
        return np.repeat(np.arange(len(images)), steps // len(images))[:, None]

    def fit(X, y, **kwargs):
        trained_on_outlier.append(2 in X[:, 0])
        return SimpleNamespace(predict=lambda x: np.zeros((len(x), 10)))

    monkeypatch.setattr(bench, "run", record_input)
    monkeypatch.setattr(bench.Readout, "fit", fit)
    bench.main()

    assert trained_on_outlier == [False] * 4 + [True] * 4
    # All four wirings must receive the same pixel within each seed.
    assert drives == [0.5 * 1 / 16] * 4 + [0.5 * 4 / 16] * 4
