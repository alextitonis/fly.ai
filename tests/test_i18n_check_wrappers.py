"""scripts/i18n-check.mjs: literal keys through named wrappers are checked.

earn.js tr(key) -> flyI18n.t(NS + key), maker.js L/h/tr -> "maker." + key,
logcheck.js tr -> `quantum.check.${k}`, home.js/site.js tr(key) full keys,
and desk.js sub-wrappers say(k) -> t("perps." + k) behind the desk. prefix
were never scanned: a typo'd key showed the raw key or English forever with
the checker green. A same-named local dictionary (boxdrop.js tr) must stay
unchecked.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def run_check(tmp_path, page_js):
    if shutil.which("node") is None:
        pytest.skip("node not available")
    tmp_path = Path(tempfile.mkdtemp(dir=tmp_path))
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "i18n-check.mjs", tmp_path / "scripts")
    i18n = tmp_path / "docs" / "assets" / "i18n"
    (i18n / "en").mkdir(parents=True)
    (i18n / "i18n.js").write_text('export const LANGUAGES = [{ code: "en" }];\n')
    (i18n / "en" / "earn.json").write_text(json.dumps({"venue": {"loading": "Loading"}}))
    (i18n / "en" / "maker.json").write_text(json.dumps({"ui": {"go": "Go"}}))
    (i18n / "en" / "quantum.json").write_text(json.dumps({"check": {"ok": "OK"}}))
    (i18n / "en" / "desk.json").write_text(json.dumps(
        {"perps": {"sum": "Sum"}, "stats": {"earn": "Earn"}}))
    (tmp_path / "docs" / "assets" / "page.js").write_text(page_js)
    for root in ("world", "flybook/web", "mine/web"):
        (tmp_path / root).mkdir(parents=True)
    return subprocess.run(["node", "scripts/i18n-check.mjs"], cwd=tmp_path,
                          capture_output=True, text=True)


WRAPPERS = """
const NS = "earn.";
function tr(key, vars) { return window.flyI18n.t(NS + key, vars); }
function L(key, en, vars) {
  const t = window.flyI18n && window.flyI18n.t;
  if (t) { const full = "maker." + key, r = t(full, vars); if (r !== full) return r; }
  return en;
}
const h = (key, en, vars) => L(key, en, vars);
"""


def test_valid_wrapper_keys_pass(tmp_path):
    result = run_check(tmp_path, WRAPPERS + """
tr("venue.loading");
L("ui.go", "Go");
h("ui.go", "Go");
""")
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("call", [
    'tr("venue.loadign");',
    'L("ui.goo", "Go");',
    'h("ui.goo", "Go");',
])
def test_typo_through_wrapper_fails(tmp_path, call):
    result = run_check(tmp_path, WRAPPERS + call + "\n")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "is not in en/" in result.stdout


def test_template_and_full_key_wrappers(tmp_path):
    page = """
import { t } from "./i18n/i18n.js";
const tr = (k, v) => t(`quantum.check.${k}`, v);
const full = (key, english) => (window.flyI18n ? window.flyI18n.t(key) : english);
tr("ok");
full("quantum.check.ok", "OK");
"""
    assert run_check(tmp_path, page).returncode == 0
    bad = page.replace('tr("ok")', 'tr("okk")')
    result = run_check(tmp_path, bad)
    assert result.returncode == 1, result.stdout + result.stderr


def test_same_named_wrappers_in_other_scopes(tmp_path):
    page = """
function t(key, vars) { return window.flyI18n.t("desk." + key, vars); }
function a() {
  const say = (k, vars) => t("stats." + k, vars);
  return say("earn");
}
function b() {
  const say = (k, vars) => t("perps." + k, vars);
  return say("sum");
}
"""
    assert run_check(tmp_path, page).returncode == 0
    bad = page.replace('say("earn")', 'say("sum")')  # desk.stats.sum does not exist
    assert run_check(tmp_path, bad).returncode == 1


def test_local_dictionary_is_not_a_wrapper(tmp_path):
    page = """
const S = { en: { hello: "Hello" } };
function tr(k, v) {
  var lang = (window.flyI18n && window.flyI18n.lang) || "en";
  var s = (S[lang] || S.en)[k] || S.en[k];
  return s;
}
tr("hello");
tr("not.a.translation.key");
"""
    result = run_check(tmp_path, page)
    assert result.returncode == 0, result.stdout + result.stderr


def test_settr_installs_wrapper_as_tr(tmp_path):
    page = """
function L(key, en, vars) {
  const t = window.flyI18n && window.flyI18n.t;
  if (t) { const full = "maker." + key, r = t(full, vars); if (r !== full) return r; }
  return en;
}
let tr = (key, en, vars) => en;
const CORE = { setTr: (fn) => { tr = fn; } };
CORE.setTr(L);
tr("ui.go", "Go");
"""
    assert run_check(tmp_path, page).returncode == 0
    bad = page.replace('tr("ui.go"', 'tr("ui.goo"')
    assert run_check(tmp_path, bad).returncode == 1
