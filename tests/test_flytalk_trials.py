"""Exercise the sender and receiver trial loops on the tiny CPU brain."""
import numpy as np
import pytest

import flytalk
from conftest import DNP01


@pytest.fixture
def talk_brain(make_brain, monkeypatch):
    monkeypatch.setattr(flytalk, "WARMUP_S", 0.04)
    monkeypatch.setattr(flytalk, "SONG_S", 0.08)

    def make(batch):
        brain = make_brain(batch=batch, noise=False)
        # Use the fixture's LC4 targets as left/right wing readouts.
        brain.cell_type[list(DNP01.values())] = flytalk.WING_MN[0]
        brain.groups = {name: np.array([], dtype=int) for name in flytalk.BEHAVIOUR}
        return brain

    return make


@pytest.mark.parametrize("batch", [1, 2, 3, 5])
def test_senders_balance_contexts_across_trials(talk_brain, batch):
    brain = talk_brain(batch)
    real = flytalk.speak(brain, 4, seed=1, tag="real")
    paired = flytalk.speak(brain, 4, seed=1, tag="rewired")
    labels = real["labels"]
    np.testing.assert_array_equal(labels, paired["labels"])
    np.testing.assert_array_equal(np.bincount(labels, minlength=4), [batch] * 4)
    for trial in labels.reshape(-1, batch):
        assert np.ptp(np.bincount(trial, minlength=4)) <= 1
    # Check the stimuli, not just the labels. Only threat drives LC4.
    np.testing.assert_array_equal(real["songs"].sum((1, 2)) > 0, labels == flytalk.NAMES.index("threat"))


@pytest.mark.parametrize("batch", [1, 2, 4, 5])
def test_receivers_include_silence_and_balance_conditions(talk_brain, batch):
    brain = talk_brain(batch)
    sound = np.zeros((3 * batch, sum(flytalk.windows(brain.dt))), np.float32)
    labels = np.arange(len(sound)) % len(flytalk.NAMES)
    result = flytalk.listen(brain, sound, labels, gain=1, trials=3, seed=2)
    np.testing.assert_array_equal(np.bincount(result["cond"], minlength=3), [batch] * 3)
    np.testing.assert_array_equal(result["heard_label"], labels[result["src"]])
    assert result["X"].shape == (3 * batch, 2)


def test_full_batches_keep_original_seeded_order(talk_brain):
    rng = np.random.default_rng(1)
    expected = np.concatenate([rng.permutation(np.tile(np.arange(4), 3)) for _ in range(3)])
    result = flytalk.speak(talk_brain(12), 3, seed=1, tag="real")
    np.testing.assert_array_equal(result["labels"], expected)
