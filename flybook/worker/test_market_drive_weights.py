"""Tests for market.drive_weights: cd flybook/worker && python -m unittest test_market_drive_weights

The brain-side modules market.py imports (episode -> flybrain, launches, prices, settings, feedflow)
are stubbed: drive_weights only needs minds.CHANNELS, RANGE_V2 and AMOUNT.
"""
from __future__ import annotations

import random
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

_episode = types.ModuleType("episode")
_episode.AMOUNT, _episode.DT = 0.8, 0.020
sys.modules["episode"] = _episode
for _name in ("launches", "feedflow"):
    sys.modules[_name] = types.ModuleType(_name)
_settings = types.ModuleType("settings")
_settings.clean = lambda s: s
sys.modules["settings"] = _settings
_prices = types.ModuleType("prices")
_prices.TOKENS, _prices.BY_SYMBOL = [], {}
sys.modules["prices"] = _prices

import market  # noqa: E402
import minds  # noqa: E402


def drive(target: float, threat: float, wind: float) -> dict:
    return {"target": {"amount": target}, "threat": {"amount": threat}, "wind": {"amount": wind}}


class DriveWeights(unittest.TestCase):
    def test_v2_full_strength_weighs_the_same_on_every_channel(self):
        # felt() v2 at strength 1, gains 1: target 0.8, threat 0.025, wind 0.4 (RANGE_V2 tops).
        # The old amount/AMOUNT weighed the full threat drive at 0.0312 against the target's 1.0.
        w = market.drive_weights(drive(0.8, 0.025, 0.4), "v2")
        self.assertEqual(w, {"target": 1.0, "threat": 1.0, "wind": 1.0})

    def test_v2_half_strength(self):
        # felt() v2 at strength 0.5, gains 1: lo + (hi - lo) * 0.5 per channel.
        w = market.drive_weights(drive(0.525, 0.0155, 0.225), "v2")
        self.assertEqual(w, {"target": 0.6562, "threat": 0.62, "wind": 0.5625})

    def test_v1_unchanged(self):
        # v1's full amount is AMOUNT on every channel, so the weights are the old amount / AMOUNT.
        self.assertEqual(market.drive_weights(drive(0.8, 0.8, 0.8), "v1"),
                         {"target": 1.0, "threat": 1.0, "wind": 1.0})
        self.assertEqual(market.drive_weights(drive(0.4, 0.4, 0.4), "v1"),
                         {"target": 0.5, "threat": 0.5, "wind": 0.5})

    def test_no_drive_no_weight(self):
        self.assertEqual(market.drive_weights(drive(0.0, 0.0, 0.0), "v2"),
                         {"target": 0.0, "threat": 0.0, "wind": 0.0})

    def test_threat_gain_actually_learns(self):
        # A panic-sell driven at full threat strength, judged good (the coin fell): the threat
        # gain moves by lr * dopamine * weight. With the old 0.0312 weight it moved ~0.003.
        mind = minds.born("f1", random.Random(0))
        mind["traits"]["lr"] = 0.1
        w = market.drive_weights(drive(0.0, 0.025, 0.0), "v2")
        minds.open_trade(mind, "ETH", 100.0, "panic_sell", w, [0.0, -0.1, 0.0, 0.5])
        learning = {"dopamine": True, "memory": True, "tubes": True}
        for _ in range(minds.HORIZON):
            minds.learn(mind, {"ETH": 90.0}, {}, learning)
        self.assertGreater(mind["learned"]["gains"]["threat"], 1.09)
        self.assertEqual(mind["learned"]["gains"]["target"], 1.0)


if __name__ == "__main__":
    unittest.main()
