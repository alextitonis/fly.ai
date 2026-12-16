"""Tests for duels.py's scoring: cd flybook/worker && python -m unittest test_duels

episode/patch pull in the brain; outcome() needs neither, so stub them out
before importing duels."""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
for name, attrs in (("episode", {"DT": 0.02}),
                    ("patch", {"FRAME_EVERY": 1, "PatchRunner": object})):
    stub = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(stub, key, value)
    sys.modules.setdefault(name, stub)
import duels  # noqa: E402


class Outcome(unittest.TestCase):
    def test_quickdraw_is_first_to_jump_and_stare_is_last(self):
        self.assertEqual(duels.outcome("quickdraw", 3, 9), 1.0)
        self.assertEqual(duels.outcome("stare", 3, 9), 0.0)
        self.assertEqual(duels.outcome("quickdraw", None, 9), 0.0)
        self.assertEqual(duels.outcome("stare", None, 9), 1.0)
        self.assertEqual(duels.outcome("quickdraw", 5, 5), 0.5)

    def test_an_unknown_kind_is_an_error_not_a_stare(self):
        with self.assertRaises(ValueError):
            duels.outcome("quickdrw", 3, 9)


if __name__ == "__main__":
    unittest.main()
