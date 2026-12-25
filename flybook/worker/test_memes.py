"""Tests for memes.color_name fallback: cd flybook/worker && python -m unittest test_memes"""
from __future__ import annotations
import sys, types, unittest
from pathlib import Path
# color_name needs neither the image stack nor HTTP; stub both so the
# fallback logic tests without PIL/requests installed.
sys.modules.setdefault("requests", types.ModuleType("requests"))
_pil = types.ModuleType("PIL")
for _n in ("Image", "ImageDraw", "ImageFont"):
    setattr(_pil, _n, types.ModuleType(_n))
sys.modules.setdefault("PIL", _pil)
sys.path.insert(0, str(Path(__file__).parent))
import memes

class ColorName(unittest.TestCase):
    def test_missing_color_is_red_not_a_crash(self):
        # prompt() passes fly.get("color", ""), which is None for a fly row
        # whose color column is null.
        self.assertEqual(memes.color_name(None), "red")
        self.assertEqual(memes.color_name(""), "red")
        self.assertEqual(memes.color_name("not-a-color"), "red")

    def test_valid_color_still_names_nearest_palette(self):
        self.assertEqual(memes.color_name("#3ddc84"), "green")

if __name__ == "__main__":
    unittest.main()
