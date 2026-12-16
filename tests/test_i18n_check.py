import json
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
CHECK = Path(__file__).resolve().parent.parent / "scripts" / "i18n-check.mjs"

pytestmark = pytest.mark.skipif(NODE is None, reason="node not on PATH")


def _tree(tmp_path, page_js):
    """A minimal repo the checker can run against: en-only, two namespaces."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(CHECK, tmp_path / "scripts" / "i18n-check.mjs")
    i18n = tmp_path / "docs" / "assets" / "i18n"
    (i18n / "en").mkdir(parents=True)
    (i18n / "i18n.js").write_text(
        'export const LANGUAGES = [{ code: "en", name: "English" }];\n')
    (i18n / "en" / "badges.json").write_text(json.dumps(
        {"state": {"working": "Working", "idle": "Idle"}}))
    (i18n / "en" / "desk.json").write_text(json.dumps(
        {"launch": {"next": "Next"}}))
    for root in ("world", "flybook/web", "mine/web"):
        (tmp_path / root).mkdir(parents=True)
    (tmp_path / "docs" / "page.js").write_text(page_js)
    return tmp_path


def _run(tmp_path):
    return subprocess.run(
        [NODE, "scripts/i18n-check.mjs"], cwd=tmp_path,
        capture_output=True, text=True)


def test_template_key_with_known_head_passes(tmp_path):
    _tree(tmp_path, "const s = t(`badges.state.${state}`);\n")
    assert _run(tmp_path).returncode == 0


def test_template_key_with_typo_head_fails(tmp_path):
    _tree(tmp_path, "const s = t(`badges.stats.${state}`);\n")
    out = _run(tmp_path)
    assert out.returncode == 1
    assert 'key prefix "badges.stats."' in out.stdout


def test_member_template_key_with_typo_head_fails(tmp_path):
    _tree(tmp_path, "const s = i18n.t(`badges.stats.${state}`);\n")
    out = _run(tmp_path)
    assert out.returncode == 1
    assert 'key prefix "badges.stats."' in out.stdout


def test_template_wrapper_resolves_bare_keys(tmp_path):
    _tree(tmp_path,
          "const t = (key, vars) => window.flyI18n.t(`desk.${key}`, vars);\n"
          'const a = t("launch.next");\n')
    assert _run(tmp_path).returncode == 0


def test_template_wrapper_reports_missing_key_through_prefix(tmp_path):
    _tree(tmp_path,
          "const t = (key, vars) => window.flyI18n.t(`desk.${key}`, vars);\n"
          'const a = t("nosuchkey");\n')
    out = _run(tmp_path)
    assert out.returncode == 1
    assert 'key "desk.nosuchkey"' in out.stdout


def test_concat_prefix_check_still_holds(tmp_path):
    _tree(tmp_path, 'const s = t("badges.stats." + state);\n')
    out = _run(tmp_path)
    assert out.returncode == 1
    assert 'key prefix "badges.stats."' in out.stdout
