"""Tests for Handler._body's Content-Length handling: cd flybook/worker && python -m unittest test_api_body

api.py imports the whole worker (chain, memes, merch, minds, settings, duels)
and reads Supabase env at import time; stub those so the body parser can be
tested without Supabase, the chain, or numba.
"""
from __future__ import annotations

import io
import os
import sys
import types
import unittest
from pathlib import Path

os.environ.setdefault("SUPABASE_URL", "https://example.invalid")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-key")
for _name in ("chain", "memes", "merch", "minds", "settings", "duels"):
    sys.modules.setdefault(_name, types.ModuleType(_name))
sys.modules["settings"].FREE_FLIES = 1
sys.modules["duels"].KINDS = ()

sys.path.insert(0, str(Path(__file__).parent))
import api  # noqa: E402


class RecordingReader(io.BytesIO):
    def __init__(self, data: bytes):
        super().__init__(data)
        self.read_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)


def handler(content_length, payload: bytes = b'{"ok": true}'):
    h = object.__new__(api.Handler)
    h.headers = {} if content_length is None else {"Content-Length": content_length}
    h.rfile = RecordingReader(payload)
    return h


class BodyContentLengthTest(unittest.TestCase):
    def test_negative_content_length_is_rejected_without_reading(self):
        # read(-1) reads to EOF: a negative length must not bypass the
        # 4096-byte cap by reading the whole stream.
        h = handler("-1", b'{"ok": true}' + b" " * 100_000)
        with self.assertRaises(api.ApiError) as caught:
            h._body()
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(h.rfile.read_sizes, [])

    def test_non_numeric_content_length_is_a_400_not_a_500(self):
        h = handler("abc")
        with self.assertRaises(api.ApiError) as caught:
            h._body()
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(h.rfile.read_sizes, [])

    def test_oversized_content_length_still_413(self):
        h = handler("4097")
        with self.assertRaises(api.ApiError) as caught:
            h._body()
        self.assertEqual(caught.exception.status, 413)

    def test_valid_and_missing_content_length_still_parse(self):
        payload = b'{"ok": true}'
        self.assertEqual(handler(str(len(payload)), payload)._body(), {"ok": True})
        self.assertEqual(handler(None, b"")._body(), {})


if __name__ == "__main__":
    unittest.main()
