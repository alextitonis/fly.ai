"""pay_design: an explicitly empty kinds list picks nothing, so it is a 400.

Only an absent/null kinds means "every product" (the documented default);
`body.get("kinds") or known` turned [] into all kinds, silently making
products the owner just deselected.
"""
from __future__ import annotations

import os
import sys
import types

import pytest

os.environ.setdefault("SUPABASE_URL", "https://example.invalid")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test")

for name in ("chain", "memes", "merch", "minds", "settings", "duels"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["settings"].FREE_FLIES = 1
sys.modules["duels"].KINDS = ()
sys.modules["chain"].TX_HASH = __import__("re").compile(r"^[0-9a-f]{64}$")
sys.modules["merch"].PRODUCTS = [{"kind": "tee"}, {"kind": "hoodie"}]

import api  # noqa: E402

TX = "a" * 64


@pytest.fixture(autouse=True)
def draft(monkeypatch):
    monkeypatch.setattr(api, "rest", lambda *a, **k: [
        {"id": 7, "user_id": "u1", "status": "draft", "tx_hash": None,
         "created_at": "2026-01-01T00:00:00Z"}])
    monkeypatch.setattr(api, "limit", lambda *a, **k: None)


def test_empty_kinds_is_refused_not_all_products():
    with pytest.raises(api.ApiError) as e:
        api.pay_design({"id": "u1"}, "0xwallet", 7, {"tx_hash": TX, "kinds": []})
    assert e.value.status == 400
    assert "pick at least one" in str(e.value)


def test_absent_kinds_still_defaults_past_validation(monkeypatch):
    # No kinds at all: validation passes and the chain check is reached.
    monkeypatch.setattr(api.chain, "paid", lambda *a: None, raising=False)
    monkeypatch.setattr(api.merch, "TREASURY", "0xt", raising=False)
    with pytest.raises(api.ApiError) as e:
        api.pay_design({"id": "u1"}, "0xwallet", 7, {"tx_hash": TX})
    assert e.value.status == 425
