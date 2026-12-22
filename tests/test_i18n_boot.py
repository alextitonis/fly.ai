"""boot.js hides a non-English page until i18n.js translates it. It is a plain
blocking script, so it cannot import LANGUAGES from i18n.js and carries its own
copy of the offered codes: only those may hide the page, because detectLang()
falls back to English for anything else (?lang=fr, a saved choice from a removed
language) and hiding would blank an English page until the reveal timeout.
This pins the two lists together so adding a language cannot drift them apart.
"""
import re
from pathlib import Path

I18N = Path(__file__).resolve().parent.parent / "docs" / "assets" / "i18n"


def test_boot_known_languages_match_i18n_languages():
    runtime = (I18N / "i18n.js").read_text(encoding="utf-8")
    offered = re.findall(r'\{\s*code:\s*"([^"]+)"', runtime)
    assert offered and offered[0] == "en"

    boot = (I18N / "boot.js").read_text(encoding="utf-8")
    match = re.search(r"var KNOWN = \[([^\]]*)\];", boot)
    assert match, "boot.js must gate the hide on its KNOWN language list"
    known = re.findall(r'"([^"]+)"', match.group(1))
    assert known == offered[1:]  # every offered non-English language, nothing else
