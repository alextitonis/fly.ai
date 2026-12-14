"""Tests for prices.py: cd flybook/worker && python -m unittest test_prices"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import prices  # noqa: E402


class FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def dex_pair(symbol: str, price: str, liquidity: float = 1000.0) -> dict:
    return {"baseToken": {"address": prices.BY_SYMBOL[symbol][2]},
            "priceUsd": price, "liquidity": {"usd": liquidity}}


class FetchTests(unittest.TestCase):
    def setUp(self):
        prices._gecko_cache.clear()
        prices._gecko_quiet_until = 0.0

    def fetch(self, dex_pairs, gecko_data=()):
        def get(url, **_kw):
            if url.startswith(prices.DEXSCREENER):
                return FakeResponse(dex_pairs if prices.BY_SYMBOL["USDG"][2] in url else [])
            return FakeResponse({"data": list(gecko_data)})
        with mock.patch.object(prices.requests, "get", side_effect=get):
            return prices.fetch()

    def test_zero_price_does_not_block_stable_fallback(self):
        got = self.fetch([dex_pair("USDG", "0"), dex_pair("ETH", "0")])
        self.assertEqual(got.get("USDG"), prices.STABLE_PRICE)
        self.assertNotIn("ETH", got)

    def test_zero_price_lets_gecko_fill_the_gap(self):
        gecko = [{"attributes": {"address": prices.BY_SYMBOL["ETH"][2], "price_usd": "3000.5"}}]
        got = self.fetch([dex_pair("ETH", "0")], gecko)
        self.assertEqual(got.get("ETH"), 3000.5)

    def test_positive_price_is_kept(self):
        got = self.fetch([dex_pair("USDG", "0.999"), dex_pair("ETH", "3000")])
        self.assertEqual(got.get("USDG"), 0.999)
        self.assertEqual(got.get("ETH"), 3000.0)


if __name__ == "__main__":
    unittest.main()
