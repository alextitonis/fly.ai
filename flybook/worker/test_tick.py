"""Tests for tick.py's replay assembly without the brain: cd flybook/worker && python -m unittest test_tick"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def stub(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


STUBS = {
    "chain": stub("chain"),
    "launches": stub("launches"),
    "market": stub("market"),
    "minds": stub("minds"),
    "settings": stub("settings", FREE_FLIES=1),
    "actions": stub("actions", ACTIONS=[{"key": "jumped"}], MIN_EXTRA=3.0, PROFILE_SAMPLES=12,
                    Z_MIN=3.0, ActionReader=object, profile_key=lambda s: ""),
    "patch": stub("patch", CHANNELS=["loom", "target", "bump"], REACH=0.2, SOCIAL_MIN=0.02,
                  TRACE_GROUPS=[], WORD_OF={}, PatchRunner=object),
    "duels": stub("duels"),
    "mating": stub("mating"),
    "calibrate": stub("calibrate", MODEL=Path("model"), git_sha=lambda: "test"),
    "episode": stub("episode", CONFIG={}, HERE=Path("."), Episodes=object, features=lambda x: x),
    "flybrain": stub("flybrain", __version__="test"),
    "flybrain.reservoir": stub("flybrain.reservoir", Readout=object),
}
saved = {name: sys.modules.get(name) for name in STUBS}
sys.modules.update(STUBS)
try:
    import tick  # noqa: E402
finally:
    for name, module in saved.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


def part(flies, event):
    return {"flies": list(flies), "event": event,
            "frames": [[[i, 0, 0, 0] for i in range(len(flies))]] * 17,
            "links": [{"from": flies[0], "to": flies[-1], "channel": "loom", "step": 3}]}


class MergeReplayTest(unittest.TestCase):
    def test_split_patch_keeps_every_part(self):
        replay = {}
        tick.merge_replay(replay, "fruit-bowl", part([f"f{i}" for i in range(12)], {"stimulus": "threat"}))
        tick.merge_replay(replay, "fruit-bowl", part(["f12"], {"stimulus": "wind"}))
        got = replay["fruit-bowl"]
        self.assertEqual(got["flies"], [f"f{i}" for i in range(13)])
        self.assertEqual(len(got["frames"]), 17)
        self.assertTrue(all(len(frame) == 13 for frame in got["frames"]))
        self.assertEqual(len(got["links"]), 2)
        self.assertEqual(got["event"], {"stimulus": "threat"})

    def test_other_patches_stay_separate(self):
        replay = {}
        tick.merge_replay(replay, "fruit-bowl", part(["a"], {"stimulus": "threat"}))
        tick.merge_replay(replay, "windowsill", part(["b"], {"stimulus": "wind"}))
        self.assertEqual(replay["fruit-bowl"]["flies"], ["a"])
        self.assertEqual(replay["windowsill"]["flies"], ["b"])


if __name__ == "__main__":
    unittest.main()
