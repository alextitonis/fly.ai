"""Tests for duels.py Elo handling: cd flybook/worker && python -m unittest test_duels

episode/patch pull in the brain stack, so they are stubbed with just the
names duels.py imports; the runner below is a canned brain batch.
"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
for name, attrs in (("episode", {"DT": 0.02}),
                    ("patch", {"FRAME_EVERY": 1, "PatchRunner": object})):
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    sys.modules[name] = mod
import duels  # noqa: E402


class FakeRunner:
    """One duel batch where a bursts first (a wins a quickdraw)."""

    class eps:
        max_batch = 2

    def run(self, direct, pos, patch_of, settings, seed, ramp):
        return {"first_hop": [0.1, 0.2], "frames": [], "links": []}


class ZeroEloTest(unittest.TestCase):
    def test_rating_defaults_only_when_missing(self):
        self.assertEqual(duels.rating({}), 1000)
        self.assertEqual(duels.rating({"elo": None}), 1000)
        self.assertEqual(duels.rating({"elo": 0}), 0)
        self.assertEqual(duels.rating({"elo": -50}), -50)

    def test_run_duels_records_and_scores_a_zero_rating(self):
        flies = {"a": {"id": "a", "elo": 0}, "b": {"id": "b", "elo": 1000}}
        rows = duels.run_duels(FakeRunner(), [{"id": 1, "kind": "quickdraw",
                                               "a_fly": "a", "b_fly": "b"}], flies, seed=1)
        self.assertEqual(rows[0]["a_elo"], 0)
        self.assertEqual(rows[0]["b_elo"], 1000)
        # Beating a 1000 from 0 is worth the full K, not the 16 of a 1000 v 1000.
        self.assertEqual(rows[0]["delta"], duels.elo_delta(0, 1000, 1.0))
        self.assertEqual(rows[0]["delta"], 32)

    def test_matchmake_sorts_a_zero_rating_below_the_field(self):
        flies = [{"id": "zero", "elo": 0}, {"id": "low", "elo": 990},
                 {"id": "mid", "elo": 1000}, {"id": "high", "elo": 1010}]
        for seed in range(200):
            pairs = duels.matchmake(flies, 1, np.random.default_rng(seed))
            for a, b in pairs:
                ids = {a["id"], b["id"]}
                if "zero" in ids:
                    # Its only neighbour in rating order is the 990 fly.
                    self.assertEqual(ids, {"zero", "low"}, f"seed {seed}")


if __name__ == "__main__":
    unittest.main()
