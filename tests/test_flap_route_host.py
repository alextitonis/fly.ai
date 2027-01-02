"""pytest tests/test_flap_route_host.py -q -- only the game's own host is fetched, not a look-alike."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "flap_game", Path(__file__).resolve().parents[1] / "flap" / "game.py")
_game = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_game)


class _Response:
    status = 200
    headers = {}

    def body(self):
        return b"x"


class _Route:
    def __init__(self, url):
        self.request = type("Req", (), {"url": url})()
        self.action = None

    def abort(self):
        self.action = "abort"

    def fetch(self):
        return _Response()

    def fulfill(self, **kwargs):
        self.action = "fulfill"


def _action(url):
    route = _Route(url)
    _game.Game._route(route)
    return route.action


def test_game_host_is_fetched():
    assert _action("https://nebezb.com/floppybird/") == "fulfill"
    assert _action("https://www.nebezb.com/game.js") == "fulfill"


def test_lookalike_hosts_are_aborted():
    assert _action("https://nebezb.com.evil.example/game.js") == "abort"
    assert _action("https://evilnebezb.com/game.js") == "abort"
    assert _action("https://nebezb.com@evil.example/game.js") == "abort"
    assert _action("https://evil.example/?nebezb.com") == "abort"
    assert _action("https://analytics.example/track") == "abort"
