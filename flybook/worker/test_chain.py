"""Tests for chain.py RPC fallback: cd flybook/worker && python -m unittest test_chain"""
from __future__ import annotations
import sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent))
import chain

class Resp:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code
    def json(self): return self._payload

class MalformedReply(unittest.TestCase):
    def setUp(self):
        self._rpcs = chain.RPCS
        chain.RPCS = ["https://one.example/rpc", "https://two.example/rpc"]
    def tearDown(self):
        chain.RPCS = self._rpcs
    def test_string_error_falls_through_to_the_next_rpc(self):
        with mock.patch.object(chain.requests, "post",
                               side_effect=[Resp({"error": "boom"}), Resp({"result": "0x1"})]):
            self.assertEqual(chain.rpc("eth_blockNumber", []), "0x1")
    def test_non_object_body_falls_through_to_the_next_rpc(self):
        with mock.patch.object(chain.requests, "post",
                               side_effect=[Resp(["boom"]), Resp({"result": "0x2"})]):
            self.assertEqual(chain.rpc("eth_blockNumber", []), "0x2")
    def test_proper_error_object_is_still_returned(self):
        with mock.patch.object(chain.requests, "post",
                               return_value=Resp({"error": {"code": -32602, "message": "bad params"}})):
            with self.assertRaises(RuntimeError):
                chain.rpc("eth_blockNumber", [])

if __name__ == "__main__":
    unittest.main()
