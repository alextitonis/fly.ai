import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import patch as patch_mod


class FakeBrain:
    batch = 2

    def __init__(self, burst_step):
        self.burst_step = burst_step

    def reset(self):
        pass

    def step(self, pos, head, social, s):
        if s == self.burst_step:
            return [np.zeros(3, int), np.empty(0, int)]
        return [np.empty(0, int), np.empty(0, int)]


class FakeEpisodes:
    warm = 1
    stim = 3
    max_batch = 2
    dn = [1]
    col = np.array([-1, 0])

    def __init__(self, brain):
        self.brain = brain

    def configure(self, settings, seed):
        return [], []


def run_with_burst(burst_step):
    runner = object.__new__(patch_mod.PatchRunner)
    runner.eps = FakeEpisodes(FakeBrain(burst_step))
    runner.cells = {ch: np.array([1]) for ch in patch_mod.CHANNELS}
    runner.gid = np.array([patch_mod.ESCAPE, -1])
    runner.wing = 0
    runner.groom_rest = 0
    return runner.run(
        [(None, 0.0)] * 2,
        np.array([[0.45, 0.5, 0.0], [0.55, 0.5, np.pi]]),
        ["p", "p"],
        [{}, {}],
        seed=1,
    )


class LastStepCauseTests(unittest.TestCase):
    def test_burst_on_last_step_is_not_recorded_as_a_cause(self):
        result = run_with_burst(3)
        self.assertEqual(result.peak[1].max(), 0)
        self.assertEqual(result.social[1].sum(), 0)
        self.assertEqual(result.links, [])
        self.assertIsNone(patch_mod.cause(result, 1))

    def test_burst_before_last_step_is_recorded_as_a_cause(self):
        result = run_with_burst(2)
        self.assertGreater(result.peak[1].max(), 0)
        self.assertIsNotNone(patch_mod.cause(result, 1))


if __name__ == "__main__":
    unittest.main()
