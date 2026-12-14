"""Tests for mating.py population cap: cd flybook/worker && python -m unittest test_mating

patch pulls in the brain stack, so it is stubbed with just the name mating.py imports.
"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
patch = types.ModuleType("patch")
patch.REACH = 0.2
sys.modules["patch"] = patch
import mating  # noqa: E402


class PopulationCapTest(unittest.TestCase):
    def test_one_tick_cannot_hatch_past_the_cap(self):
        pairs = [("a", "b", "brain"), ("c", "d", "brain"), ("e", "f", "matched")]
        # 149 active + 3 children would be 152 active: only the first pair fits.
        self.assertEqual(mating.pairs_that_fit(pairs, mating.POPULATION_CAP - 1), pairs[:1])
        self.assertEqual(mating.pairs_that_fit(pairs, mating.POPULATION_CAP - 2), pairs[:2])

    def test_room_to_spare_and_at_or_over_the_cap(self):
        pairs = [("a", "b", "brain"), ("c", "d", "matched")]
        self.assertEqual(mating.pairs_that_fit(pairs, 100), pairs)
        self.assertEqual(mating.pairs_that_fit(pairs, mating.POPULATION_CAP), [])
        self.assertEqual(mating.pairs_that_fit(pairs, mating.POPULATION_CAP + 10), [])


if __name__ == "__main__":
    unittest.main()
