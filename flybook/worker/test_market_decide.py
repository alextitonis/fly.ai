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

    # --- amend v2: dead-PLUS-live holdings (nalaa-tralalaa review, 9 Dec 12:23 WIB) ---
    def _dead_plus_live(self):
        pools = dict(self.pools)
        pools["LIVE"] = {"symbol": "LIVE", "kind": "fly", "status": "live", "price": 0.01,
                         "pool_eth": 100.0, "pool_tokens": 10000.0}
        prices = dict(self.prices, LIVE=0.01)
        pf = self.portfolio()
        pf["holdings"]["LIVE"] = {"qty": 1000.0, "cost_eth": 1.0}
        return pools, prices, pf

    def test_dead_plus_live_panic_sell_sells_live(self):
        # DEAD is the worst pnl (-4.0) and the threat, LIVE is +9.0: the v1 filter
        # dropped the whole panic_sell option, losing the turn; the amend picks
        # the extreme among tradeable holdings only, so LIVE is panic-sold.
        pools, prices, pf = self._dead_plus_live()
        for pick in (market.PICK_REF_V2, None):
            trade, action, _ = market.decide(pf, [{"key": "jumped", "z": 5.0}], self.drive,
                                             prices, self.mind, dict(market.ALL_LEARNING),
                                             random.Random(1), pools, pick)
            self.assertEqual(action, "panic_sell")
            self.assertEqual(trade["symbol"], "LIVE")
            self.assertEqual(trade["qty"], 1000.0)
            self.assertGreaterEqual(trade["eth"], market.MIN_TRADE_ETH)
            pools, prices, pf = self._dead_plus_live()  # decide() mutates pools/portfolio

    def test_dead_plus_live_backed_up_sells_live(self):
        pools, prices, pf = self._dead_plus_live()
        trade, action, _ = market.decide(pf, [{"key": "backed_up", "z": 3.0}], self.drive,
                                         prices, self.mind, dict(market.ALL_LEARNING),
                                         random.Random(1), pools, market.PICK_REF_V2)
        self.assertEqual(action, "sell")
        self.assertEqual(trade["symbol"], "LIVE")
        self.assertEqual(trade["qty"], 500.0)
        self.assertGreaterEqual(trade["eth"], market.MIN_TRADE_ETH)

if __name__ == "__main__":
    unittest.main()
