"""Tests for the count argument of sweep.py / inject.py (issue #145).

The experiment scripts import numpy, pyarrow and the flybrain package at
module level, so they are imported here with those modules stubbed out:
the count parsing under test does not touch them, and the stubs keep this
file runnable without the ~260 MB connectome download. The stubs are
installed only while importing the scripts and are restored afterwards, so
the rest of the suite keeps the real modules.
"""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_STUBS = ("numpy", "pyarrow", "pyarrow.feather", "flybrain", "flybrain.eyes")


@pytest.fixture(scope="module")
def scripts():
    """Import sweep/inject with the heavy modules stubbed; restore after."""
    saved = {name: sys.modules.get(name) for name in _STUBS}
    try:
        for name in _STUBS:
            sys.modules[name] = types.ModuleType(name)
        sys.modules["flybrain"].DATA = Path("/nonexistent")
        sys.modules["flybrain"].FlyBrain = object
        sys.modules["flybrain.eyes"].Eyes = object
        sys.modules["flybrain.eyes"].blob_for = lambda *a, **k: None
        import sweep
        import inject

        yield {"sweep": sweep, "inject": inject}
    finally:
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod


@pytest.mark.parametrize("module", ["sweep", "inject"])
def test_parse_count_no_arg_runs_whole_grid(scripts, module):
    assert scripts[module].parse_count(["prog"]) is None


@pytest.mark.parametrize("module", ["sweep", "inject"])
@pytest.mark.parametrize(
    "arg,expected", [("1", 1), ("2", 2), ("13", 13), ("100", 100)]
)
def test_parse_count_valid(scripts, module, arg, expected):
    assert scripts[module].parse_count(["prog", arg]) == expected


@pytest.mark.parametrize("module", ["sweep", "inject"])
def test_parse_count_ignores_extra_args(scripts, module):
    assert scripts[module].parse_count(["prog", "2", "extra"]) == 2


@pytest.mark.parametrize("module", ["sweep", "inject"])
@pytest.mark.parametrize("arg", ["-1", "0", "abc", "2.5", ""])
def test_parse_count_rejects_bad_count(scripts, module, arg, capsys):
    with pytest.raises(SystemExit) as exc:
        scripts[module].parse_count(["prog", arg])
    assert exc.value.code == 2
    assert "usage:" in capsys.readouterr().err


def test_grid_lengths_match_issue(scripts):
    # The issue's numbers: -1 runs 12 of 13 sweep settings, 3 of 4 regimes.
    assert len(scripts["sweep"].GRID) == 13
    assert len(scripts["inject"].REGIMES) == 4


@pytest.mark.parametrize(
    "module,argv", [("sweep", ["sweep.py", "-1"]), ("inject", ["inject.py", "0"])]
)
def test_main_rejects_bad_count_before_touching_brain(
    scripts, module, argv, monkeypatch
):
    # parse_count runs first in main(): a bad count exits 2 before the
    # brain is built. (With the stubs, a parse placed after the brain
    # setup would fail with AttributeError instead.)
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        scripts[module].main()
    assert exc.value.code == 2
