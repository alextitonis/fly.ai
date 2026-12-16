"""Tests for jobs.py's FLYBOOK_JOBS parsing: cd flybook/worker && python -m unittest test_jobs"""
from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import jobs  # noqa: E402


class ParseNames(unittest.TestCase):
    def parse(self, raw):
        out = io.StringIO()
        with redirect_stdout(out):
            names = jobs.parse_names(raw)
        return names, out.getvalue()

    def test_unset_means_every_loop_and_empty_means_none(self):
        self.assertEqual(self.parse(None)[0], list(jobs.LOOPS))
        self.assertEqual(self.parse("")[0], [])

    def test_a_typo_warns_instead_of_silently_switching_a_loop_off(self):
        names, warning = self.parse("keepr,merch")
        self.assertEqual(names, ["merch"])
        self.assertIn("keepr", warning)

    def test_a_repeated_name_starts_its_loop_once(self):
        names, _ = self.parse("keeper, merch,keeper")
        self.assertEqual(names, ["keeper", "merch"])


if __name__ == "__main__":
    unittest.main()
