"""Regression test: emit("*") must call each wildcard hook once, not twice."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "drone_events", Path(__file__).resolve().parent.parent / "drone" / "events.py"
)
events = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(events)


def test_emit_wildcard_calls_wildcard_hooks_once():
    bus = events.Events()
    seen = []
    bus.on("*", lambda e: seen.append(e.name))
    bus.emit("*")
    assert seen == ["*"]
    bus.emit("crash")
    assert seen == ["*", "crash"]
