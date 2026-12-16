"""Tests for jobs.py's FLYBOOK_JOBS parsing: cd flybook/worker && python -m unittest test_jobs"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import jobs  # noqa: E402


class JobNames(unittest.TestCase):
    def test_a_loop_listed_twice_starts_once(self):
        self.assertEqual(jobs.job_names("autopilot,autopilot,keeper"), ["autopilot", "keeper"])

    def test_unset_is_all_and_empty_is_none(self):
        self.assertEqual(jobs.job_names(None), list(jobs.LOOPS))
        self.assertEqual(jobs.job_names(""), [])

    def test_unknown_names_and_spaces_are_dropped(self):
        self.assertEqual(jobs.job_names(" keeper , nope ,merch"), ["keeper", "merch"])


if __name__ == "__main__":
    unittest.main()
