"""Regression test: stored timestamps without an offset must not crash eligible()."""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import types
from pathlib import Path

# mating.py imports its worker siblings; stub them so this test stays standalone.
for _name in ("settings", "patch"):
    sys.modules.setdefault(_name, types.ModuleType(_name))
sys.modules["patch"].REACH = 0.1

_worker = Path(__file__).resolve().parent.parent / "flybook" / "worker"
_spec = importlib.util.spec_from_file_location("flybook_mating", _worker / "mating.py")
mating = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mating)


def test_naive_stored_timestamps_against_aware_now():
    now = dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc)
    rested = {"id": "a", "owner": "o1", "auto_born": True,
              "created_at": "2026-12-10T00:00:00", "last_mated_at": "2026-12-15T00:00:00"}
    cooling = {"id": "b", "owner": "o2", "auto_born": False,
               "created_at": "2026-12-10T00:00:00", "last_mated_at": "2026-12-16T12:00:00"}
    assert [f["id"] for f in mating.eligible([rested, cooling], now)] == ["a"]
