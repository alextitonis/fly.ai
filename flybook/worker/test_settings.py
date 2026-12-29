"""Tests for settings.clean: cd flybook/worker && python -m unittest test_settings"""
from __future__ import annotations
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import settings

class CleanStrict(unittest.TestCase):
    def test_a_non_string_dial_level_is_a_value_error_not_a_crash(self):
        # [] is unhashable: `level not in DIAL_LEVELS` raised TypeError, which the
        # API does not catch (it turns ValueError into a 400), and the tick's
        # non-strict clean crashed on it too
        with self.assertRaises(ValueError):
            settings.clean({"dials": {"escape": []}}, strict=True)
        self.assertEqual(settings.clean({"dials": {"escape": []}}),
                         {"senses": {}, "temperament": {}, "dials": {}})
    def test_a_misspelt_setting_is_refused_not_silently_defaulted(self):
        for raw in ({"senses": {"eye": 2.0}}, {"temperament": {"excitabilty": 1.1}},
                    {"dials": {"escap": "off"}}):
            with self.assertRaises(ValueError, msg=str(raw)):
                settings.clean(raw, strict=True)
            # the tick still just drops what it does not know
            self.assertEqual(settings.clean(raw), {"senses": {}, "temperament": {}, "dials": {}})
    def test_a_group_that_is_not_an_object_is_refused_even_when_falsy(self):
        for raw in ({"senses": []}, {"senses": 0}, {"dials": ""}):
            with self.assertRaises(ValueError, msg=str(raw)):
                settings.clean(raw, strict=True)
    def test_valid_settings_still_clean_as_before(self):
        self.assertEqual(
            settings.clean({"name": "x", "senses": {"eyes": 1.5}, "dials": {"escape": "off"}}, strict=True),
            {"senses": {"eyes": 1.5}, "temperament": {}, "dials": {"escape": "off"}})

if __name__ == "__main__":
    unittest.main()
