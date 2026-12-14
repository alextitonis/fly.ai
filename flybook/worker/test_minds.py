"""Tests for minds.py inheritance: cd flybook/worker && python -m unittest test_minds"""
from __future__ import annotations

import random
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import minds  # noqa: E402


def parent(fly_id: str, tag: str, memories: int = 80) -> dict:
    mind = minds.born(fly_id, random.Random(1), style="all")
    mind["memory"] = [{"state": [0.0, 0.0, 0.0, 0.0], "action": "buy", "reward": 0.0, "src": tag, "i": i}
                      for i in range(memories)]
    return mind


class ChildMemoryTest(unittest.TestCase):
    def test_both_parents_memories_survive_the_size_cap(self):
        for seed in (0, 2):
            child = minds.child("c", parent("a", "A"), parent("b", "B"), random.Random(seed))
            self.assertIn(child["inherit"], ("all", "partial"))
            self.assertEqual(len(child["memory"]), child["traits"]["memory_size"])
            self.assertEqual(set(Counter(m["src"] for m in child["memory"])), {"A", "B"})

    def test_one_parent_memories_keep_their_order(self):
        child = minds.child("c", parent("a", "A"), None, random.Random(0))
        kept = [m["i"] for m in child["memory"]]
        self.assertEqual(kept, list(range(80 - len(kept), 80)))


if __name__ == "__main__":
    unittest.main()
