"""A 0/inf price is no answer: it must not beat a real pair, block the
GeckoTerminal gap-fill, or be cached as fresh. Control: highest-liquidity
real price still wins. Run: python3 -m unittest test_prices_zero
(PRICES_PATH env points at an alternate prices.py, e.g. the base file.)"""
from __future__ import annotations
import importlib.util, os, unittest
from pathlib import Path
from unittest import mock

_path = os.environ.get("PRICES_PATH", str(Path(__file__).parent / "prices.py"))
_spec = importlib.util.spec_from_file_location("prices_under_test", _path)
prices = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(prices)
ETH = prices.TOKENS[0][2]

class Resp:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code
    def raise_for_status(self): pass
    def json(self): return self._payload

def pair(price, liquidity):
    return {"baseToken": {"address": ETH}, "priceUsd": price, "liquidity": {"usd": liquidity}}

class ZeroPrice(unittest.TestCase):
    def setUp(self):
        prices._gecko_cache.clear(); prices._gecko_quiet_until = 0.0

    def test_dex_zero_price_pair_does_not_beat_real_pair(self):
        ok = Resp([pair("0", 10**9), pair("123.5", 1000)])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp([])]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})

    def test_fetch_zero_from_dex_still_gap_filled_by_gecko(self):
        dex = [Resp([pair("0", 10**9)]), Resp([])]
        gecko = [Resp({"data": [{"attributes": {"address": ETH, "price_usd": "99"}}]}), Resp({"data": []})]
        with mock.patch.object(prices.requests, "get", side_effect=dex + gecko):
            got = prices.fetch(5)
        self.assertEqual(got.get("ETH"), 99.0)

    def test_gecko_zero_is_not_returned_or_cached(self):
        ok = Resp({"data": [{"attributes": {"address": ETH, "price_usd": "0"}}]})
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp({"data": []})]):
            self.assertEqual(prices._gecko(5, [t[0] for t in prices.TOKENS]), {})
        self.assertNotIn("ETH", prices._gecko_cache)

    def test_broken_liquidity_does_not_beat_or_block_real_pair(self):
        for liq in ("junk", "inf", "nan"):
            ok = Resp([pair("999", liq), pair("123.5", 1000)])
            with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp([])]):
                self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})

    def test_broken_liquidity_only_pair_still_answers(self):
        ok = Resp([pair("50", "junk")])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp([])]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 50.0})

    def test_control_highest_liquidity_real_price_wins(self):
        ok = Resp([pair("100", 1000), pair("123.5", 2000)])
        with mock.patch.object(prices.requests, "get", side_effect=[ok, Resp([])]):
            self.assertEqual(prices._dexscreener([t[2] for t in prices.TOKENS], 5), {"ETH": 123.5})

if __name__ == "__main__":
    unittest.main()
