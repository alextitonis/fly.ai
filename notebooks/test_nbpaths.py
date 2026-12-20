"""Tests for notebooks/nbpaths.py:  python -m pytest notebooks/test_nbpaths.py -q"""
import importlib.util
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("nbpaths", HERE / "nbpaths.py")
nbpaths = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nbpaths)


def test_root_is_found_from_the_file_not_the_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert nbpaths.NOTEBOOKS == HERE
    assert nbpaths.ROOT == HERE.parent
    assert (nbpaths.ROOT / "notebooks" / "nbpaths.py").is_file()


@pytest.fixture
def repo(monkeypatch, tmp_path):
    """A stand-in repository: tmp/repo/notebooks/, so out_dir() creates folders there, not in the real repo."""
    root = tmp_path / "repo"
    (root / "notebooks").mkdir(parents=True)
    monkeypatch.setattr(nbpaths, "ROOT", root)
    monkeypatch.setattr(nbpaths, "NOTEBOOKS", root / "notebooks")
    return root


def test_out_dir_refuses_a_symlink_out_of_notebooks(repo, monkeypatch, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (repo / "notebooks" / "link").symlink_to(outside, target_is_directory=True)
    monkeypatch.chdir(repo)
    with pytest.raises(ValueError):
        nbpaths.out_dir("link/escape")
    assert not (outside / "escape").exists()


@pytest.mark.parametrize("cwd", ["root", "notebooks"])
def test_out_dir_is_the_same_from_root_and_notebooks(repo, monkeypatch, cwd):
    monkeypatch.chdir(repo if cwd == "root" else repo / "notebooks")
    out = nbpaths.out_dir("smell")
    assert out == repo / "notebooks" / "smell"
    assert out.is_dir()
    assert nbpaths.out_dir("") == repo / "notebooks"


def test_out_dir_refuses_other_working_directories(repo, monkeypatch, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    with pytest.raises(RuntimeError, match="repository root or notebooks/"):
        nbpaths.out_dir("smell")
    monkeypatch.chdir(repo / "notebooks" / ".." / "..")    # the folder above the repository
    with pytest.raises(RuntimeError):
        nbpaths.out_dir("smell")
    assert not (repo / "notebooks" / "smell").exists()


@pytest.mark.parametrize("bad", ["../escape", "/tmp/x", "a/../../b", "a\\b"])
def test_out_dir_stays_inside_notebooks(repo, monkeypatch, bad):
    monkeypatch.chdir(repo)
    with pytest.raises(ValueError):
        nbpaths.out_dir(bad)


def test_out_dir_refuses_a_symlink_out_of_notebooks(repo, monkeypatch, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (repo / "notebooks" / "link").symlink_to(outside, target_is_directory=True)
    monkeypatch.chdir(repo)
    with pytest.raises(ValueError):
        nbpaths.out_dir("link/escape")
    assert not (outside / "escape").exists()


@pytest.mark.parametrize("cwd", ["root", "notebooks"])
def test_show_is_relative_to_the_root(repo, monkeypatch, cwd):
    monkeypatch.chdir(repo if cwd == "root" else repo / "notebooks")
    out = nbpaths.out_dir("smell")
    assert nbpaths.show(out / "kc.csv") == "notebooks/smell/kc.csv"
    assert nbpaths.show(out) == "notebooks/smell"
    rel = Path("smell/kc.csv") if cwd == "notebooks" else Path("notebooks/smell/kc.csv")
    assert nbpaths.show(rel) == "notebooks/smell/kc.csv"     # relative input, from the cwd


def test_show_never_returns_an_absolute_path(repo, monkeypatch, tmp_path):
    monkeypatch.chdir(repo)
    for p in [repo / "notebooks" / "x.png", repo, Path("notebooks")]:
        assert not Path(nbpaths.show(p)).is_absolute()
    with pytest.raises(ValueError):
        nbpaths.show(tmp_path / "outside.csv")
    with pytest.raises(ValueError):
        nbpaths.show("/etc/passwd")
