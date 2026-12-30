"""partials.mjs must refuse a marker without its pair instead of silently
leaving the page's footer/tabs stale (four docs pages kept a closing
<!-- /@footer --> with no opening marker and stopped receiving updates)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent
_SCRIPT = _REPO / "scripts" / "partials.mjs"


def _fixture(tmp_path: Path, page: str) -> Path:
    (tmp_path / "scripts").mkdir()
    shutil.copy(_SCRIPT, tmp_path / "scripts" / "partials.mjs")
    footer = tmp_path / "docs" / "assets" / "partials"
    footer.mkdir(parents=True)
    (footer / "footer.html").write_text("<footer>new</footer>\n")
    tabs = tmp_path / "mine" / "web" / "partials"
    tabs.mkdir(parents=True)
    (tabs / "tabs.html").write_text('<div class="tabs"></div>\n')
    (tmp_path / "docs" / "research").mkdir()
    (tmp_path / "docs" / "page.html").write_text(page)
    return tmp_path / "scripts" / "partials.mjs"


def _run(script: Path) -> subprocess.CompletedProcess:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    return subprocess.run([node, str(script)], capture_output=True, text=True)


def test_closing_marker_without_opening_is_an_error(tmp_path):
    script = _fixture(tmp_path, "<footer>old</footer>\n<!-- /@footer -->\n")
    result = _run(script)
    assert result.returncode == 1
    assert "closing marker <!-- /@footer --> has no opening marker" in result.stderr


def test_paired_markers_stamp_the_partial(tmp_path):
    script = _fixture(
        tmp_path, "<!-- @footer -->\n<footer>old</footer>\n<!-- /@footer -->\n")
    result = _run(script)
    assert result.returncode == 0, result.stdout + result.stderr
    page = (tmp_path / "docs" / "page.html").read_text()
    assert "<footer>new</footer>" in page
