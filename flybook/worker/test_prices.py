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

    def test_dexscreener_skips_a_malformed_row_and_keeps_the_rest(self):
        addr, addr2 = prices.TOKENS[0][2], prices.TOKENS[1][2]
        ok = Resp([{"baseToken": {"address": addr}, "priceUsd": "123.5", "liquidity": {"usd": 1000}},
                   {"baseToken": {"address": addr2}, "priceUsd": "not-a-number", "liquidity": {"usd": 10}},
                   {"baseToken": {"address": addr2}, "priceUsd": "inf", "liquidity": {"usd": "deep"}}])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp([])]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})
    def test_gecko_skips_a_non_finite_price_and_keeps_the_rest(self):
        addr, addr2 = prices.TOKENS[0][2], prices.TOKENS[1][2]
        ok = Resp({"data": [{"attributes": {"address": addr, "price_usd": "99"}},
                            {"attributes": {"address": addr2, "price_usd": "inf"}}]})
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp({"data": []})]):
            self.assertEqual(prices._gecko(5, [t[0] for t in prices.TOKENS]), {"ETH": 99.0})

if __name__ == "__main__":
    unittest.main()
