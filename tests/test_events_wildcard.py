"""Regression test: a "*" hook is delivered once per emit, even when the
emitted name is itself "*".

events.py is standalone (stdlib only), so import it by path.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "drone_events", Path(__file__).resolve().parent.parent / "drone" / "events.py"
)
_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _mod
_spec.loader.exec_module(_mod)
Events = _mod.Events


def test_wildcard_hook_fires_once_for_star_emit():
    bus = Events()
    got = []
    bus.on("*", got.append)
    assert bus.emit("*", t=1.0) is True
    assert len(got) == 1


def test_specific_and_wildcard_hooks_still_both_fire():
    bus = Events()
    seen = []
    bus.on("crash", lambda e: seen.append("specific"))
    bus.on("*", lambda e: seen.append("wildcard"))
    bus.emit("crash", t=2.0)
    assert seen == ["specific", "wildcard"]
