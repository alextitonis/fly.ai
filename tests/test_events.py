"""pytest tests/test_events.py -q -- drone.events: no double dispatch, a failing hook is reported once and switched off."""
from drone.events import Events


def test_wildcard_hook_runs_once_on_emit_star():
    bus, seen = Events(), []
    bus.on("*", lambda e: seen.append(e.name))
    assert bus.emit("*", t=1.0) is True
    assert seen == ["*"]
    assert bus.counts["*"] == 1


def test_wildcard_hook_runs_once_per_named_emit():
    bus, seen = Events(), []
    bus.on("*", lambda e: seen.append(e.name))
    bus.emit("crash", t=1.0)
    assert seen == ["crash"]


def test_failing_hook_on_name_and_wildcard_is_called_and_reported_once(capsys):
    bus, calls = Events(), []

    def broken(event):
        calls.append(event.name)
        raise RuntimeError("boom")

    bus.on("crash", broken)
    bus.on("*", broken)
    assert bus.emit("crash", t=1.0) is True
    assert calls == ["crash"]
    assert capsys.readouterr().err.count("failed and is off") == 1
    # Switched off: a later emit never calls it again, and reports nothing more.
    assert bus.emit("crash", t=2.0) is True
    assert calls == ["crash"]
    assert capsys.readouterr().err == ""


def test_failing_hook_does_not_block_other_hooks(capsys):
    bus, seen = Events(), []

    def broken(event):
        raise RuntimeError("boom")

    bus.on("crash", broken)
    bus.on("crash", lambda e: seen.append("good"))
    bus.on("*", lambda e: seen.append("wild"))
    assert bus.emit("crash", t=1.0) is True
    assert seen == ["good", "wild"]
    assert capsys.readouterr().err.count("failed and is off") == 1
    # The good hooks still fire on the next emit; the broken one stays off.
    assert bus.emit("crash", t=2.0) is True
    assert seen == ["good", "wild", "good", "wild"]
    assert capsys.readouterr().err == ""
