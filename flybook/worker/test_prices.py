"""Tests for prices.py without the network: cd flybook/worker && python -m unittest test_prices"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import prices  # noqa: E402

NVDA = prices.BY_SYMBOL["NVDA"][2]
ETH = prices.BY_SYMBOL["ETH"][2]
USDG = prices.BY_SYMBOL["USDG"][2]
OTHER = "0x" + "33" * 20


class FakeResponse:
    def __init__(self, pairs):
        self._pairs = pairs

    def raise_for_status(self):
        pass

    def json(self):
        return self._pairs


class QuoteSideTest(unittest.TestCase):
    def test_a_token_on_the_quote_side_of_its_deepest_pool_is_priced(self):
        pairs = [
            {"baseToken": {"address": NVDA}, "quoteToken": {"address": USDG},
             "priceUsd": "140", "priceNative": "140", "liquidity": {"usd": 1_000}},
            {"baseToken": {"address": OTHER}, "quoteToken": {"address": NVDA},
             "priceUsd": "3", "priceNative": "0.02", "liquidity": {"usd": 500_000}},
            {"baseToken": {"address": ETH}, "quoteToken": {"address": USDG},
             "priceUsd": "3000", "priceNative": "3000", "liquidity": {"usd": 900_000}},
        ]
        with mock.patch.object(prices.requests, "get", return_value=FakeResponse(pairs)):
            got = prices._dexscreener([NVDA, ETH, USDG], 1)
        self.assertEqual(got["NVDA"], 150.0)
        self.assertEqual(got["ETH"], 3000.0)
        self.assertEqual(got["USDG"], 1.0)


if __name__ == "__main__":
    unittest.main()
