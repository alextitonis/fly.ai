"""scripts/i18n-check.mjs: markup keys must name a real English leaf string."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def run_check(tmp_path, page):
    if shutil.which("node") is None:
        pytest.skip("node not available")
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "i18n-check.mjs", tmp_path / "scripts")
    i18n = tmp_path / "docs" / "assets" / "i18n"
    (i18n / "en").mkdir(parents=True)
    (i18n / "fr").mkdir()
    (i18n / "i18n.js").write_text(
        'export const LANGUAGES = [{ code: "en" }, { code: "fr" }];\n')
    strings = ('{"hi": "Hi", "nav": {"home": "Home"}, '
               '"cat": {"one": "{count} cat", "other": "{count} cats"}}')
    (i18n / "en" / "app.json").write_text(strings)
    (i18n / "fr" / "app.json").write_text(strings)
    (tmp_path / "docs" / "index.html").write_text(page)
    for root in ("world", "flybook/web", "mine/web"):
        (tmp_path / root).mkdir(parents=True)
    return subprocess.run(["node", "scripts/i18n-check.mjs"], cwd=tmp_path,
                          capture_output=True, text=True)


def test_valid_markup_and_plural_keys_pass(tmp_path):
    result = run_check(tmp_path, '<p data-i18n="app.hi"></p>'
                                 '<script>t("app.cat", { count: 2 });</script>')
    assert result.returncode == 0, result.stdout + result.stderr


def test_typo_namespace_in_markup_is_an_error(tmp_path):
    # data-i18n is always a translation key, unlike a bare t(...) call that might
    # be some other object's method: a typo'd namespace must not be skipped,
    # or the element silently stays in English forever.
    result = run_check(tmp_path, '<p data-i18n="appp.hi"></p>')
    assert result.returncode == 1
    assert 'key "appp.hi" has no namespace "appp"' in result.stdout


def test_intermediate_path_is_not_a_key(tmp_path):
    # The runtime lookup only returns strings and plural objects, so a key
    # naming an intermediate object renders as the key itself: flag it.
    result = run_check(tmp_path, '<script>t("app.nav");</script>')
    assert result.returncode == 1
    assert 'key "app.nav" is not in en/app.json' in result.stdout
