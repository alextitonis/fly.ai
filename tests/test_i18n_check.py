"""i18n-check must check the strings inside word lists, not only plain keys.

Flinder (and slots/roulette) keep word lists as JSON arrays read by index
(flinder.profile.jobs.3, flinder.swipe.rejected.0 -- the latter carries a
{name} placeholder). flatten() used to drop arrays entirely, so a locale
list with a broken placeholder or an extra entry passed the check that
promises "each string keeps English's {placeholders}".
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent
_SCRIPT = _REPO / "scripts" / "i18n-check.mjs"


def _fixture(tmp_path: Path, es: dict) -> Path:
    (tmp_path / "scripts").mkdir()
    shutil.copy(_SCRIPT, tmp_path / "scripts" / "i18n-check.mjs")
    i18n = tmp_path / "docs" / "assets" / "i18n"
    (i18n / "en").mkdir(parents=True)
    (i18n / "es").mkdir()
    (i18n / "i18n.js").write_text(
        'export const LANGUAGES = [{ code: "en" }, { code: "es" }];\n')
    (i18n / "en" / "flinder.json").write_text(json.dumps(
        {"swipe": {"rejected": ["{name} said no", "{name} flew off"]}}))
    (i18n / "es" / "flinder.json").write_text(json.dumps(es))
    for root in ("world", "flybook/web", "mine/web"):
        (tmp_path / root).mkdir(parents=True)
    return tmp_path / "scripts" / "i18n-check.mjs"


def _run(script: Path) -> subprocess.CompletedProcess:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    return subprocess.run([node, str(script)], capture_output=True, text=True)


def test_list_entry_placeholder_mismatch_is_an_error(tmp_path):
    script = _fixture(tmp_path, {"swipe": {"rejected": ["{nombre} dijo no", "{name} se fue"]}})
    result = _run(script)
    assert result.returncode == 1
    assert "swipe.rejected.0 placeholders" in result.stdout


def test_extra_list_entry_is_an_error(tmp_path):
    script = _fixture(tmp_path, {"swipe": {"rejected": ["{name} dijo no", "{name} se fue", "extra"]}})
    result = _run(script)
    assert result.returncode == 1
    assert "extra key swipe.rejected.2" in result.stdout


def test_matching_list_passes(tmp_path):
    script = _fixture(tmp_path, {"swipe": {"rejected": ["{name} dijo no", "{name} se fue"]}})
    result = _run(script)
    assert result.returncode == 0, result.stdout + result.stderr


def test_prototype_named_extra_key_is_an_error_not_a_crash(tmp_path):
    script = _fixture(tmp_path, {"swipe": {"rejected": ["{name} dijo no", "{name} se fue"]},
                                 "constructor": "x"})
    result = _run(script)
    assert result.returncode == 1
    assert "extra key constructor" in result.stdout


def test_prototype_named_extra_file_is_an_error(tmp_path):
    script = _fixture(tmp_path, {"swipe": {"rejected": ["{name} dijo no", "{name} se fue"]}})
    (tmp_path / "docs" / "assets" / "i18n" / "es" / "constructor.json").write_text("{}")
    result = _run(script)
    assert result.returncode == 1
    assert "es/constructor.json: no English file" in result.stdout
