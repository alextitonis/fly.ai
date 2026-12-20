"""A blank FLY_JEPA_DATA is unset, not the current directory (drone/jepa.py).

Path("") is ".", so an empty CI/Docker env entry would write gigabytes of
JEPA frames into the cwd (the repo, which syncs) instead of ~/fly-data/jepa,
the same defect a blank FLY_DATA had in flybrain/data.py.
"""
import importlib.util
from pathlib import Path

JEPA = Path(__file__).resolve().parent.parent / "drone" / "jepa.py"


def _load_jepa(name):
    spec = importlib.util.spec_from_file_location(name, JEPA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_blank_fly_jepa_data_env_falls_back_to_home(monkeypatch):
    monkeypatch.setenv("FLY_JEPA_DATA", "  ")
    assert _load_jepa("jepa_blank").DATA == Path.home() / "fly-data" / "jepa"


def test_empty_fly_jepa_data_env_falls_back_to_home(monkeypatch):
    monkeypatch.setenv("FLY_JEPA_DATA", "")
    assert _load_jepa("jepa_empty").DATA == Path.home() / "fly-data" / "jepa"


def test_tilde_fly_jepa_data_env_expands_to_home(monkeypatch):
    monkeypatch.setenv("FLY_JEPA_DATA", "~/fly-data/jepa")
    assert _load_jepa("jepa_tilde").DATA == Path.home() / "fly-data" / "jepa"


def test_fly_jepa_data_env_still_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("FLY_JEPA_DATA", str(tmp_path / "frames"))
    assert _load_jepa("jepa_set").DATA == tmp_path / "frames"
