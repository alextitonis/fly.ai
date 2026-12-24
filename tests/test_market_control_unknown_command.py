"""A mistyped market_control command shows usage, not a credential crash.

main() read SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY (and flybook/.env)
before it looked at the command, so `market_control.py stats` on a box
without the market credentials died with KeyError: 'SUPABASE_URL'
instead of printing the usage the module already had for unknown
commands. The command is now validated before the environment is
touched; status/pause/resume are unchanged.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import types
from pathlib import Path

# market_control imports requests at module level; the command check
# needs no network.
sys.modules.setdefault("requests", types.ModuleType("requests"))

_spec = importlib.util.spec_from_file_location(
    "market_control",
    Path(__file__).resolve().parents[1] / "flybook" / "worker" / "market_control.py",
)
market_control = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(market_control)


def _run(argv):
    old = sys.argv
    sys.argv = argv
    try:
        market_control.main()
    finally:
        sys.argv = old


def test_unknown_command_shows_usage_without_touching_env():
    def forbidden():
        raise AssertionError("env() must not run for an unknown command")

    old_env = market_control.env
    market_control.env = forbidden
    try:
        for argv in (["market_control.py", "stats"], ["market_control.py", "Pause"],
                     ["market_control.py", "stop"]):
            try:
                _run(argv)
            except SystemExit as exc:
                assert "status" in str(exc) and "pause" in str(exc), exc
            else:
                raise AssertionError(f"{argv} did not exit")
    finally:
        market_control.env = old_env


def test_status_still_reads_env_and_reports():
    calls = []

    class _Response:
        def json(self):
            return [{"paused": True, "note": "why", "updated_at": "2026-12-24T00:00:00+00:00"}]

    def fake_get(url, headers=None, timeout=None):
        calls.append(url)
        return _Response()

    old_env, old_get = market_control.env, getattr(market_control.requests, "get", None)
    market_control.env = lambda: ("https://example.invalid", "test-key")
    market_control.requests.get = fake_get
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            _run(["market_control.py", "status"])
    finally:
        market_control.env = old_env
        if old_get is None:
            del market_control.requests.get
        else:
            market_control.requests.get = old_get
    assert calls and "market_control" in calls[0]
    assert "PAUSED" in out.getvalue() and "why" in out.getvalue()
