"""Tests for prices.py batch failures: cd flybook/worker && python -m unittest test_prices"""
from __future__ import annotations
import sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent))
import prices

class Resp:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code
    def raise_for_status(self): pass
    def json(self): return self._payload

class BatchFailure(unittest.TestCase):
    def setUp(self):
        prices._gecko_cache.clear(); prices._gecko_quiet_until = 0.0
    def test_dexscreener_keeps_first_batch_when_second_fails(self):
        addr = prices.TOKENS[0][2]
        ok = Resp([{"baseToken": {"address": addr}, "priceUsd": "123.5", "liquidity": {"usd": 1000}}])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, RuntimeError("503")]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})
    def test_gecko_keeps_first_batch_when_second_fails(self):
        addr = prices.TOKENS[0][2]
        ok = Resp({"data": [{"attributes": {"address": addr, "price_usd": "99"}}]})
        with mock.patch.object(prices.requests, "get", side_effect=[ok, RuntimeError("down")]):
            self.assertEqual(prices._gecko(5, [t[0] for t in prices.TOKENS]), {"ETH": 99.0})
    def test_gecko_keeps_first_batch_when_second_returns_null_data(self):
        addr = prices.TOKENS[0][2]
        ok = Resp({"data": [{"attributes": {"address": addr, "price_usd": "99"}}]})
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp({"data": None})]):
            self.assertEqual(prices._gecko(5, [t[0] for t in prices.TOKENS]), {"ETH": 99.0})
    def test_fetch_both_sources_down_is_empty_not_stable_only(self):
        with mock.patch.object(prices.requests, "get", side_effect=RuntimeError("down")):
            self.assertEqual(prices.fetch(5), {})
    def test_dexscreener_all_batches_fail_is_empty_not_raise(self):
        with mock.patch.object(prices.requests, "get", side_effect=RuntimeError("down")):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {})

class MalformedPair(unittest.TestCase):
    def test_junk_liquidity_pair_does_not_discard_the_round(self):
        addr = prices.TOKENS[0][2]
        ok = Resp([{"baseToken": {"address": addr}, "priceUsd": "100", "liquidity": {"usd": "n/a"}},
                   {"baseToken": {"address": addr}, "priceUsd": "123.5", "liquidity": {"usd": 1000}},
                   "junk", {"baseToken": "junk", "priceUsd": "1"}])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp({"pairs": []})]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})
    def test_nan_liquidity_does_not_block_a_real_pair(self):
        addr = prices.TOKENS[0][2]
        ok = Resp([{"baseToken": {"address": addr}, "priceUsd": "100", "liquidity": {"usd": float("nan")}},
                   {"baseToken": {"address": addr}, "priceUsd": "123.5", "liquidity": {"usd": 1000}}])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp([])]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})

if __name__ == "__main__":
    unittest.main()
