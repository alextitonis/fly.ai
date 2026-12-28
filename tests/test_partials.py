"""scripts/partials.mjs: the active tab is marked wherever data-tab sits in the tag."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_tabs_marked_when_data_tab_is_not_the_first_attribute(tmp_path):
    if shutil.which("node") is None:
        pytest.skip("node not available")
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "partials.mjs", tmp_path / "scripts")
    footer = tmp_path / "docs" / "assets" / "partials"
    footer.mkdir(parents=True)
    (footer / "footer.html").write_text("<footer>F</footer>\n")
    (tmp_path / "docs" / "research").mkdir(parents=True)
    tabs = tmp_path / "mine" / "web" / "partials"
    tabs.mkdir(parents=True)
    # href first, data-tab last: attribute order is not significant in HTML, so
    # reordering the partial must not silently drop the active-tab marking.
    (tabs / "tabs.html").write_text(
        '<div>\n<a href="/">Mine</a>\n<a href="/jobs" data-tab="jobs">Jobs</a>\n</div>\n')
    page = tmp_path / "mine" / "web" / "jobs.html"
    page.write_text("<!-- @tabs:jobs -->\nold\n<!-- /@tabs -->\n")

    result = subprocess.run(["node", "scripts/partials.mjs"], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    stamped = page.read_text()
    assert '<a class="on" href="/jobs">Jobs</a>' in stamped
    assert "data-tab" not in stamped

    again = subprocess.run(["node", "scripts/partials.mjs"], cwd=tmp_path,
                           capture_output=True, text=True)
    assert again.returncode == 0, again.stdout + again.stderr
    assert page.read_text() == stamped
