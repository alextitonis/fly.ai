"""clean(strict=True) is the API's validation: a typo'd key inside a group must raise, not silently tune nothing."""
from __future__ import annotations

import pytest

from settings import clean


@pytest.mark.parametrize("raw", [
    {"senses": {"eye": 2.0}},                    # typo for eyes
    {"temperament": {"excitabilty": 1.1}},
    {"dials": {"escpe": "off"}},
    {"senses": {"eyes": 1.5, "antenna": 1.5}},   # one good key does not excuse the typo
])
def test_strict_rejects_unknown_keys_inside_a_group(raw):
    with pytest.raises(ValueError, match="unknown"):
        clean(raw, strict=True)


def test_strict_still_accepts_known_keys_and_other_body_fields():
    # api.create_fly passes the whole body (name/color/patch_id/...) minus style: top level stays open
    out = clean({"name": "x", "senses": {"eyes": 1.5}, "dials": {"escape": "off"}}, strict=True)
    assert out == {"senses": {"eyes": 1.5}, "temperament": {}, "dials": {"escape": "off"}}


def test_non_strict_still_drops_unknown_keys():
    assert clean({"senses": {"eye": 2.0}}) == {"senses": {}, "temperament": {}, "dials": {}}
