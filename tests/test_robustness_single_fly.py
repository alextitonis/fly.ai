"""Single-fly robustness trials should retain the same fly axis as larger batches."""
import sys
from pathlib import Path

import numpy as np
import pytest

from conftest import A, B, N, SENS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from notebooks.robustness import robustness_sims as sims  # noqa: E402


@pytest.mark.parametrize("batch", [1, 2])
def test_trial_counts_simultaneous_spikes_and_latency(make_brain, batch):
    brain = make_brain(batch=batch, noise=False)
    # Stimulating A makes both B and SENS fire one step later.
    counts, first, total = sims._batch_trial(
        brain, [A], 1.5, seed=0, warm=0, steps=2, read=np.array([B, SENS])
    )
    np.testing.assert_array_equal(counts, np.ones((2, batch)))
    np.testing.assert_array_equal(first, np.ones((2, batch)))
    np.testing.assert_array_equal(total, np.tile([[1], [3]], (1, batch)))


@pytest.mark.parametrize("batch", [1, 2])
def test_bump_counts_wedges_and_non_epg_spikes(make_brain, batch):
    brain = make_brain(batch=batch, noise=False)
    wedge = np.full(N, 8)  # outside the eight wedges
    wedge[B], wedge[SENS] = 2, 5
    counts, total = sims._bump_run(brain, wedge, [A], {"level": 1.5, "on": 0, "off": 1}, 2)
    expected = np.zeros((2, 8, batch))
    expected[1, [2, 5], :] = 1
    np.testing.assert_array_equal(counts, expected)
    np.testing.assert_array_equal(total, np.tile([[1], [2]], (1, batch)))
