"""Tests for memes.check_idea with a stubbed OpenRouter answer: cd flybook/worker && python -m unittest test_memes_check_idea"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import memes  # noqa: E402


class FakeResponse:
    def __init__(self, content: str):
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


def check(content: str) -> None:
    with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test"}), \
            mock.patch.object(memes.requests, "post", return_value=FakeResponse(content)):
        memes.check_idea("a fly in a tiny hat")


class CheckIdeaTest(unittest.TestCase):
    def test_allow_true_passes(self):
        check('{"allow": true, "reason": "fine"}')

    def test_allow_false_is_refused(self):
        with self.assertRaises(memes.MemeError) as caught:
            check('{"allow": false, "reason": "no"}')
        self.assertEqual(caught.exception.status, 400)

    def test_non_object_verdict_counts_as_no(self):
        for content in ('["allow"]', '"allow"', "true", "42", "null"):
            with self.subTest(content=content), self.assertRaises(memes.MemeError) as caught:
                check(content)
            self.assertEqual(caught.exception.status, 400)


if __name__ == "__main__":
    unittest.main()
