"""Tests for mating.brain_pairs placement guards: cd flybook/worker && python -m unittest test_mating"""
from __future__ import annotations
import sys, types, unittest
from pathlib import Path
# mating imports settings/patch (the brain patch runner); stub both so the
# pairing logic is tested without loading a brain.
sys.modules.setdefault("settings", types.SimpleNamespace(breed=lambda a, b, rng: {}))
sys.modules.setdefault("patch", types.SimpleNamespace(REACH=0.2))
sys.path.insert(0, str(Path(__file__).parent))
import mating

def fly(fid, owner, x, y):
    return {"id": fid, "owner": owner, "patch_id": "p1", "x": x, "y": y}

class BrainPairsPlacement(unittest.TestCase):
    def test_candidate_with_x_but_no_y_is_skipped_not_a_crash(self):
        pool = {"a": fly("a", "o1", 0.5, 0.5), "b": fly("b", "o2", 0.55, None),
                "c": fly("c", "o3", 0.56, 0.5)}
        pairs = mating.brain_pairs(["a"], pool)
        self.assertEqual([(a["id"], b["id"]) for a, b in pairs], [("a", "c")])

    def test_reader_with_x_but_no_y_is_skipped_not_a_crash(self):
        pool = {"a": fly("a", "o1", 0.5, None), "c": fly("c", "o3", 0.56, 0.5)}
        self.assertEqual(mating.brain_pairs(["a"], pool), [])

if __name__ == "__main__":
    unittest.main()
