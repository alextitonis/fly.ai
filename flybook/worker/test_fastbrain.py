"""Tests for fastbrain.py without the brain files: cd flybook/worker && python -m unittest test_fastbrain"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[2]))   # the flybrain package
from fastbrain import FastBrain  # noqa: E402


def _brain() -> FastBrain:
    """A FastBrain shell with just the state step() touches: no connectome load."""
    b = object.__new__(FastBrain)
    b.device, b.batch, b.n, b.dt = "cpu", 1, 3, 0.020
    b.decay, b.tonic, b.gain = np.float32(1.0), 0.0, 1.0
    b.noise_hz, b.noise_amp, b.eye_gain = 0.0, 0.22, 0.0
    b.refractory_steps, b.steps = 0, 0
    b.v = np.zeros((3, 1), np.float32)
    b.fired = np.empty(0, np.int64)
    b.rng = np.random.default_rng(0)
    b.indptr = np.zeros(4, np.int64)                 # no synapses
    b.indices = np.empty(0, np.int64)
    b.weights = np.empty(0, np.float32)
    b._visual = np.empty(0, np.int64)
    b._current = None
    b.xp = np
    return b


class DuplicateInjectTest(unittest.TestCase):
    def test_a_neuron_listed_twice_receives_the_amount_twice(self):
        # FlyBrain.step adds a duplicated index twice (np.add.at); FastBrain is
        # the same model with a cheaper step, so it must too. Fancy-index +=
        # silently dropped the repeat, halving the drive.
        duplicate, two_pairs = _brain(), _brain()
        duplicate.step(inject=[([0, 0], 0.3)])
        two_pairs.step(inject=[([0], 0.3), ([0], 0.3)])
        self.assertTrue(np.array_equal(duplicate.v, two_pairs.v))
        self.assertAlmostEqual(float(duplicate.v[0, 0]), 0.6, places=6)


if __name__ == "__main__":
    unittest.main()
