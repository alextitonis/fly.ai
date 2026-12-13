"""Tests for tick.py's poke consumption without the brain: cd flybook/worker && python -m unittest test_tick"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))


def stub(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


STUBS = {
    "chain": stub("chain"),
    "launches": stub("launches"),
    "market": stub("market"),
    "minds": stub("minds"),
    "settings": stub("settings", FREE_FLIES=1),
    "actions": stub("actions", ACTIONS=[{"key": "jumped"}], MIN_EXTRA=3.0, PROFILE_SAMPLES=12,
                    Z_MIN=3.0, ActionReader=object, profile_key=lambda s: ""),
    "patch": stub("patch", CHANNELS=["loom", "target", "bump"], REACH=0.2, SOCIAL_MIN=0.02,
                  TRACE_GROUPS=[], WORD_OF={}, PatchRunner=object),
    "duels": stub("duels"),
    "mating": stub("mating"),
    "calibrate": stub("calibrate", MODEL=Path("model"), git_sha=lambda: "test"),
    "episode": stub("episode", CONFIG={}, HERE=Path("."), Episodes=object, features=lambda x: x),
    "flybrain": stub("flybrain", __version__="test"),
    "flybrain.reservoir": stub("flybrain.reservoir", Readout=object),
}
saved = {name: sys.modules.get(name) for name in STUBS}
sys.modules.update(STUBS)
try:
    import tick  # noqa: E402
finally:
    for name, module in saved.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


class FakeStore:
    """House flies only, two patches, one poke per patch; records what gets consumed."""

    def __init__(self):
        self.consumed: list[int] = []
        self.patches = [{"id": "patch-a", "event_mix": {"nothing": 1.0}},
                        {"id": "patch-b", "event_mix": {"nothing": 1.0}}]
        # patch-b has no flies at all: dormant owner, cut by the round cap, or just empty.
        self.flies = [{"id": "fly-a", "patch_id": "patch-a", "owner": None,
                       "x": 0.5, "y": 0.5, "heading": 0.0}]
        self.pokes = [{"id": 11, "patch_id": "patch-a", "stimulus": "threat", "x": 0.5, "y": 0.5},
                      {"id": 22, "patch_id": "patch-b", "stimulus": "threat", "x": 0.5, "y": 0.5}]

    def house(self):
        return self.patches, self.flies

    def pending_pokes(self):
        return list(self.pokes)

    def begin_tick(self, row):
        return {"id": 1, **row}

    def add_posts(self, rows):
        return []

    def add_threads(self, rows):
        pass

    def set_positions(self, moves):
        pass

    def consume_pokes(self, ids, tick_id):
        self.consumed.extend(ids)

    def finish_tick(self, tick_id, stats):
        pass


class FakeEps:
    words = ["nothing", "threat"]
    types = np.array(["t0"])
    max_batch = 12

    def cite(self, counts, mean, sd):
        return []


class FakeReader:
    own, rest = {}, {}

    def missing(self, settings):
        return []

    def fit_profiles(self, new, seed=0):
        pass

    def read(self, counts, wing, keys):
        return [False] * len(counts)


class FakeRunner:
    def run(self, direct, pos, patch_of, settings, seed=0):
        n = len(direct)
        return {"counts": np.zeros((n, 1)), "wing": np.zeros(n),
                "positions": [[float(p[0]), float(p[1]), 0.0] for p in pos],
                "trace": [np.zeros((1, 1)) for _ in range(n)],
                "frames": [[[0, 0, 0, 0] for _ in range(n)]],
                "links": []}

    def cause(self, res, i, label_rule):
        return None


class FakeTranslator:
    def predict(self, features):
        return np.zeros((len(features), 2))


VOCAB = {"test": {"precision": {"nothing": 1.0, "threat": 0.9},
                  "recall": {"nothing": 1.0, "threat": 0.9}},
         "rest": {"mean": [0.0], "sd": [1.0], "types": ["t0"]},
         "config": {}, "version": "test", "thresholds": {}}


class PokeConsumeTest(unittest.TestCase):
    def run_one_tick(self):
        store = FakeStore()
        stats = tick.run_tick(store, FakeEps(), FakeReader(), FakeRunner(), FakeTranslator(),
                              VOCAB, np.random.default_rng(1), min_precision=0.5)
        return store, stats

    def test_poke_for_patch_with_no_flies_stays_pending(self):
        store, _ = self.run_one_tick()
        self.assertEqual(store.consumed, [11])

    def test_tick_still_runs_and_consumes_the_fired_poke(self):
        store, stats = self.run_one_tick()
        self.assertEqual(stats["flies"], 1)
        self.assertIn(11, store.consumed)


if __name__ == "__main__":
    unittest.main()
