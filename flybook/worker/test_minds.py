"""Tests for non-finite price/flux handling in minds.py: cd flybook/worker && python3 -m unittest test_minds"""
from __future__ import annotations

import json
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import minds  # noqa: E402


class MindsNonFiniteTest(unittest.TestCase):
    def test_clip_and_trade_reward_handle_non_finite_values(self):
        self.assertEqual(minds.clip(float("nan"), -1.0, 1.0), 0.0)
        self.assertEqual(minds.clip(float("nan"), 0.05, 5.0), 0.05)
        self.assertEqual(minds.clip(float("inf"), -1.0, 1.0), 1.0)
        self.assertEqual(minds.clip(float("-inf"), -1.0, 1.0), -1.0)

        for bad in (float("nan"), float("inf"), float("-inf")):
            self.assertEqual(minds.trade_reward({"price": 1.0, "action": "buy", "symbol": "FOO"}, bad), 0.0)
            self.assertEqual(minds.trade_reward({"price": bad, "action": "buy", "symbol": "FOO"}, 1.0), 0.0)

        # Finite price_now == 0.0 (rugged coin) still produces a large finite negative reward.
        rug = minds.trade_reward({"price": 1.0, "action": "buy", "symbol": "FOO"}, 0.0)
        self.assertTrue(math.isfinite(rug) and rug < -30.0)

    def test_learn_ignores_non_finite_prices_and_flux_and_stays_jsonb_safe(self):
        m = minds.born("fly-1", random.Random(42))
        minds.open_trade(m, "BADOPEN", float("nan"), "buy", {"target": 1.0}, [0.1, 0.0, 0.0, 0.5])
        self.assertEqual(len(m["learned"]["open"]), 0)

        minds.open_trade(m, "FOO", 1.0, "buy", {"target": 1.0}, [0.1, 0.0, 0.0, 0.5])
        for _ in range(minds.HORIZON - 1):
            minds.learn(m, {}, {}, m["learning"])

        dop = minds.learn(m, {"FOO": float("nan")}, {"BAZ": float("nan")}, m["learning"])
        self.assertEqual(dop, 0.0)
        self.assertTrue(math.isfinite(m["stats"]["rewards"]) and m["stats"]["rewards"] == 0.0)
        self.assertEqual(m["memory"], [])
        self.assertLessEqual(m["tubes"]["BAZ"], 1.0)
        json.dumps(m, allow_nan=False)

        # Once a finite price arrives next round, the open trade is judged normally.
        dop2 = minds.learn(m, {"FOO": 1.1}, {}, m["learning"])
        self.assertTrue(math.isfinite(dop2) and dop2 > 0.0)
        self.assertTrue(math.isfinite(m["stats"]["rewards"]) and len(m["memory"]) == 1)
        json.dumps(m, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
