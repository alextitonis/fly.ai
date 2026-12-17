"""A wildcard event fires its hooks once, not once as its name and once as the wildcard."""
from __future__ import annotations

import sys
from pathlib import Path

_DRONE = Path(__file__).resolve().parent.parent / "drone"
if str(_DRONE) not in sys.path:
    sys.path.insert(0, str(_DRONE))

from events import Events  # noqa: E402


def test_wildcard_event_fires_wildcard_hooks_once():
    bus = Events()
    calls = []
    bus.on("*", lambda e: calls.append(e.name))
    bus.emit("*", t=1.0)
    assert calls == ["*"]
    bus.emit("crash", t=2.0)
    assert calls == ["*", "crash"]
