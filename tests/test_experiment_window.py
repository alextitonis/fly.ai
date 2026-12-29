"""experiment.run divides by the time it actually counted, not a hard-coded 2 s."""
from __future__ import annotations

import numpy as np
import pytest

import experiment


def test_rates_use_the_window_actually_counted(make_brain):
    # dt = 0.03: int(3.0 / dt) = 100 steps and the first 34 are dropped by the
    # `s * dt >= 1.0` warmup, so the counted window is 66 * 0.03 = 1.98 s.
    # The old code divided by SECONDS - 1.0 = 2.0 s, understating every rate by 1%.
    brain = make_brain(noise=True, dt=0.03)
    rates = experiment.run(brain, lambda t: None, "dark")

    brain.reset(64)
    counts = {g: 0 for g in brain.groups}
    counted = 0
    for s in range(int(experiment.SECONDS / brain.dt)):
        fired = brain.step(None)
        if s * brain.dt >= 1.0:
            counted += 1
            hit = np.zeros(brain.n, bool)
            hit[fired] = True
            for g, idx in brain.groups.items():
                counts[g] += hit[idx].sum()
    assert counted == 66
    window = counted * brain.dt
    for g, idx in brain.groups.items():
        expected = counts[g] / (len(idx) * window)
        assert rates[g] == pytest.approx(expected, rel=1e-9), g
