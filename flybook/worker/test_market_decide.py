"""Tests for market.decide with dead fly coins (no Supabase, no network):
cd flybook/worker && python -m unittest test_market_decide"""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import market  # noqa: E402
import minds  # noqa: E402


class DecideDeadCoinTest(unittest.TestCase):
    def setUp(self):
        self.pools = {"DEAD": {"symbol": "DEAD", "kind": "fly", "status": "dead", "price": 0.001,
                               "pool_eth": 0.001, "pool_tokens": 1000.0}}
        self.prices = {"DEAD": 0.001, "ETH": 2500.0}
        self.mind = minds.born("f1", random.Random(1))
        self.drive = {"target": {"symbol": "ETH", "move": 0.05, "tube": 1.0, "z": 3.0, "amount": 0.5},
                      "threat": {"symbol": "DEAD", "move": -0.5, "z": -4.0, "amount": 0.5},
                      "wind": {"chop": 0.1, "z": 0.5, "amount": 0.1}}
        self.did = [{"key": "jumped", "z": 5.0}, {"key": "turned", "z": 4.0}]

    def portfolio(self):
        return {"fly_id": "f1", "eth": 100.0, "holdings": {"DEAD": {"qty": 1000.0, "cost_eth": 5.0}},
                "start_eth": 100.0, "value_eth": 101.0, "trades": 0}

    def test_dead_coin_panic_sell_falls_through_to_the_buy(self):
        for pick in (market.PICK_REF_V2, None):
            trade, action, _ = market.decide(self.portfolio(), self.did, self.drive, self.prices, self.mind,
                                             dict(market.ALL_LEARNING), random.Random(1), self.pools, pick)
            self.assertEqual(action, "buy")
            self.assertEqual(trade["symbol"], "ETH")

    def test_dead_coin_only_action_holds(self):
        trade, action, _ = market.decide(self.portfolio(), [{"key": "jumped", "z": 5.0}], self.drive,
                                         self.prices, self.mind, dict(market.ALL_LEARNING),
                                         random.Random(1), self.pools, market.PICK_REF_V2)
        self.assertIsNone(trade)
        self.assertEqual(action, "hold")


if __name__ == "__main__":
    unittest.main()
