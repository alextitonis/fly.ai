"""Tests for actions.py profile import: cd flybook/worker && python -m unittest test_actions"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
# actions.py only needs Episodes as a type and settings.clean for profile keys;
# stub both so the test does not load the brain.
episode = types.ModuleType("episode")
episode.Episodes = object
sys.modules.setdefault("episode", episode)
settings = types.ModuleType("settings")
settings.clean = lambda raw, strict=False: raw or {}
sys.modules.setdefault("settings", settings)
import actions  # noqa: E402

WIDTH = len(actions.ACTIONS) + 2


def reader() -> actions.ActionReader:
    r = object.__new__(actions.ActionReader)
    r.own = {}
    return r


class ImportProfilesTest(unittest.TestCase):
    def test_non_finite_profile_is_skipped_not_known(self):
        r = reader()
        saved = {
            "nan-mean": {"mean": [float("nan")] * WIDTH, "sd": [1.0] * WIDTH},
            "inf-sd": {"mean": [0.0] * WIDTH, "sd": [float("inf")] * WIDTH},
            "good": {"mean": [0.0] * WIDTH, "sd": [2.0] * WIDTH},
        }
        self.assertEqual(r.import_profiles(saved), 1)
        self.assertEqual(list(r.own), ["good"])

    def test_good_profile_round_trips(self):
        r = reader()
        r.import_profiles({"good": {"mean": [1.0] * WIDTH, "sd": [0.5] * WIDTH}})
        mean, sd = r.own["good"]
        self.assertTrue((mean == 1.0).all())
        self.assertTrue((sd == actions.SD_FLOOR).all())  # sd floored as before


if __name__ == "__main__":
    unittest.main()
