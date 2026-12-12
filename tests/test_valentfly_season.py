"""ValentFLY episode readings: each candidate measured from a fresh state."""
from pathlib import Path
import random
import sys

import numpy as np

VALENTFLY_DIR = Path(__file__).resolve().parents[1] / "valentfly"
if str(VALENTFLY_DIR) not in sys.path:
    sys.path.insert(0, str(VALENTFLY_DIR))

import season as valentfly_season  # noqa: E402


class _Brain:
    """Voltage that just accumulates whatever is injected, until reset."""

    def __init__(self):
        self.resets = []
        self.state = 0.0

    def reset(self, seed=None):
        self.resets.append(seed)
        self.state = 0.0

    def step(self, eye_drive=None, inject=()):
        self.state += sum(amount for _idx, amount in inject)
        return np.empty(0, np.int64)


class _Trace:
    def __init__(self, brain):
        self.brain, self.resets = brain, 0

    def reset(self):
        self.resets += 1

    def observe(self, fired):
        return np.array([self.brain.state])


class _Encoder:
    def stimulate(self, seat, strength):
        return np.array([seat]), strength


def test_each_candidate_is_measured_from_a_fresh_state():
    # The brain/trace used to be reset once per episode, so each reading
    # accumulated every earlier candidate's stimulation: with compat
    # [6, 6, 0, 4, 8] the zero-compatibility seat still read higher than the
    # first seat. Every date now starts from the same seed, so readings track
    # that candidate's own strength alone.
    brain = _Brain()
    trace = _Trace(brain)
    episode = valentfly_season.run_episode(brain, trace, _Encoder(), random.Random(0))

    assert episode["compat"] == [6, 6, 0, 4, 8]
    assert len(brain.resets) == 5 and len(set(brain.resets)) == 1   # same paired baseline
    assert trace.resets == 5
    readings = [r["value_before"] for r in episode["rounds"][:5]]
    assert readings[0] == readings[1]          # equal compat, equal reading
    assert readings[2] < readings[3] < readings[0] < readings[4]
