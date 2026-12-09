"""Tests for launches.py pool math (no Supabase, no network): cd flybook/worker && python -m unittest test_launches"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import launches  # noqa: E402


def pool(eth: float = 10.0, tokens: float = 800_000_000.0) -> dict:
    return {"symbol": "TEST", "kind": "fly", "status": "live",
            "pool_eth": eth, "pool_tokens": tokens, "price": eth / tokens}


class BuyFeeTest(unittest.TestCase):
    def test_buy_keeps_the_fee_in_the_pool(self):
        c = pool()
        out = launches.buy(c, 1.0)
        self.assertAlmostEqual(c["pool_eth"], 11.0)
        self.assertAlmostEqual(out, 72_528_871.51, delta=1.0)
        self.assertGreater(c["pool_eth"] * c["pool_tokens"], 10.0 * 800_000_000.0)

    def test_sell_keeps_the_fee_in_the_pool(self):
        c = pool()
        k_before = c["pool_eth"] * c["pool_tokens"]
        launches.sell(c, 8_000_000.0)
        self.assertGreater(c["pool_eth"] * c["pool_tokens"], k_before)

    def test_round_trip_keeps_both_fees(self):
        c = pool()
        out = launches.buy(c, 1.0)
        got = launches.sell(c, out)
        self.assertLess(got, 1.0)                    # the trader paid both fees
        self.assertGreater(c["pool_eth"], 10.0)      # ...and both stayed in the pool
        self.assertAlmostEqual(c["pool_eth"], 10.00572, delta=0.001)


if __name__ == "__main__":
    unittest.main()
