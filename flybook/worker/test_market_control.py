"""Tests for market_control.py replies: cd flybook/worker && python -m unittest test_market_control"""
from __future__ import annotations
import os, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent))
import market_control

class Resp:
    def __init__(self, payload): self._payload = payload
    def json(self): return self._payload

class ErrorReply(unittest.TestCase):
    def setUp(self):
        os.environ["SUPABASE_URL"] = "https://example.supabase.co"
        os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-key"
    def test_error_object_is_reported_not_keyerror(self):
        err = Resp({"message": "permission denied for table market_control", "code": "42501"})
        with mock.patch.object(market_control.requests, "get", return_value=err), \
             mock.patch.object(sys, "argv", ["market_control.py", "status"]):
            with self.assertRaises(SystemExit) as ctx:
                market_control.main()
        self.assertIn("permission denied", str(ctx.exception))
    def test_empty_rows_still_means_running(self):
        with mock.patch.object(market_control.requests, "get", return_value=Resp([])), \
             mock.patch.object(sys, "argv", ["market_control.py", "status"]):
            market_control.main()   # prints running, raises nothing

if __name__ == "__main__":
    unittest.main()
