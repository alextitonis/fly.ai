"""Tests for duels.py ratings: cd flybook/worker && python -m unittest test_duels"""
from __future__ import annotations
import sys, types, unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
# duels imports the brain runner for run_duels; matchmake/elo need none of it
for name, attrs in [("episode", {"DT": 0.02}), ("patch", {"FRAME_EVERY": 1, "PatchRunner": object})]:
    mod = types.ModuleType(name)
    for k, v in attrs.items(): setattr(mod, k, v)
    sys.modules.setdefault(name, mod)
import duels

class EloZero(unittest.TestCase):
    def test_zero_rated_fly_sorts_as_zero_not_a_thousand(self):
        flies = [{"id": "zero", "elo": 0}, {"id": "five", "elo": 5}]
        pairs = duels.matchmake(flies, 10, np.random.default_rng(0))
        self.assertEqual({f["id"] for f in pairs[0]}, {"zero", "five"})
    def test_missing_rating_still_defaults_to_a_thousand(self):
        self.assertEqual(duels._elo({}), 1000)
        self.assertEqual(duels._elo({"elo": 0}), 0)

if __name__ == "__main__":
    unittest.main()
