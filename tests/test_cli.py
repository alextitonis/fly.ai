"""The `flybrain` command line (flybrain/__main__.py) dispatches each
subcommand with the flags it was given. Nothing else exercised it: flipping
--sensory-input or dropping --force/--url would have passed every test."""
from pathlib import Path

import pytest

from flybrain import __main__ as cli
from flybrain import web


def test_download_passes_data_url_and_force(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli, "download",
                        lambda data, url, force=False: calls.append((data, url, force)))
    cli.main(["download", "--data", "/tmp/brain", "--url", "https://example.test/b", "--force"])
    assert calls == [(Path("/tmp/brain"), "https://example.test/b", True)]
    assert "brain files in /tmp/brain" in capsys.readouterr().out


def test_export_passes_sensory_input_flag(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(web, "export_web",
                        lambda out, data, sensory_input=False:
                        calls.append((out, data, sensory_input)) or {"neurons": 3})
    cli.main(["export", "--web", "/tmp/site", "--data", "/tmp/brain", "--sensory-input"])
    cli.main(["export", "--web", "/tmp/site", "--data", "/tmp/brain"])
    assert calls == [(Path("/tmp/site"), Path("/tmp/brain"), True),
                     (Path("/tmp/site"), Path("/tmp/brain"), False)]
    assert "{'neurons': 3}" in capsys.readouterr().out


def test_info_reports_missing_files_and_how_to_fetch_them(tmp_path, capsys):
    cli.main(["info", "--data", str(tmp_path)])
    out = capsys.readouterr().out
    assert f"data folder: {tmp_path}" in out
    assert "brain.npz: missing" in out and "weights.npz: missing" in out
    assert "flybrain download" in out
    assert "cuda:" in out


def test_info_reports_present_files_without_the_download_hint(tmp_path, capsys):
    (tmp_path / "brain.npz").write_bytes(b"x" * 2_000_000)
    (tmp_path / "weights.npz").write_bytes(b"x" * 3_000_000)
    cli.main(["info", "--data", str(tmp_path)])
    out = capsys.readouterr().out
    assert "brain.npz: 2 MB" in out and "weights.npz: 3 MB" in out
    assert "flybrain download" not in out
