"""Regression test: same_neurons ranks neurons (all 5 time bins), not single columns."""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"


@pytest.fixture()
def checks_mod(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(DRONE_DIR))
    g = types.ModuleType("gestures")
    g.FRAMES = 30
    g.GESTURES = ["still", "swipe left", "swipe right", "swipe up", "swipe down", "push", "pull"]

    def dn_features(counts):  # same layout as gestures.dn_features: column = bin * dn + neuron
        n = counts.shape[1] // 5
        return np.log1p(np.stack([counts[:, i * n:(i + 1) * n].sum(1) for i in range(5)], 1)
                        .reshape(len(counts), -1).astype(np.float32))

    g.dn_features = dn_features
    monkeypatch.setitem(sys.modules, "gestures", g)
    sys.modules.pop("readout_checks", None)
    return importlib.import_module("readout_checks")


def test_same_neuron_in_different_bins_overlaps(checks_mod) -> None:
    # Neuron 3 carries the class: in bin 0 for the first training half, in
    # bin 4 for the second. As neurons they are the same unit (IoU 1 at k=1);
    # as feature columns they were disjoint (IoU 0).
    tr = np.zeros((80, 30, 4), np.float32)
    ty = np.arange(80) % 2
    tr[:40, 0:6, 3] = np.where(ty[:40] == 1, 5.0, 0.0)[:, None]
    tr[40:, 24:30, 3] = np.where(ty[40:] == 1, 5.0, 0.0)[:, None]
    te = np.zeros((20, 30, 4), np.float32)
    ey = np.arange(20) % 2
    te[:, 0:6, 3] = np.where(ey == 1, 5.0, 0.0)[:, None]
    te[:, 24:30, 3] = np.where(ey == 1, 5.0, 0.0)[:, None]
    res = checks_mod.same_neurons(tr, ty, te, ey, k=1)
    assert res["iou"] == 1.0
