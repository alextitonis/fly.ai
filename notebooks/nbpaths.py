"""Where notebook outputs go, and how to print their paths.

    from nbpaths import out_dir, show
    OUT = out_dir("smell")                 # notebooks/smell/, created if needed
    print("saved", show(OUT / "x.csv"))    # notebooks/smell/x.csv, never an absolute path

The repository root is found from where this file sits (notebooks/nbpaths.py), not from the working
directory. So the result is the same whether the notebook runs with notebooks/ or the repository root as
its working directory, including `jupyter nbconvert --execute notebooks/x.ipynb` from the root.
From any other working directory, out_dir() raises an error instead of writing somewhere unexpected.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath

NOTEBOOKS = Path(__file__).resolve().parent
ROOT = NOTEBOOKS.parent


def _check_cwd() -> None:
    cwd = Path.cwd().resolve()
    if cwd not in (ROOT, NOTEBOOKS):
        raise RuntimeError(
            "run this notebook with the repository root or notebooks/ as the working directory "
            f"(it is {cwd.name!r}, which is neither); outputs go to notebooks/<name>/"
        )


def out_dir(name: str) -> Path:
    """notebooks/<name>/, created if it doesn't exist. name="" is notebooks/ itself.

    Raises RuntimeError if the working directory is neither the repository root nor notebooks/,
    and ValueError if `name` would leave notebooks/ (including through a symlinked folder)."""
    _check_cwd()
    rel = PurePosixPath(name)
    if rel.is_absolute() or ".." in rel.parts or "\\" in name:
        raise ValueError(f"out_dir() takes a folder name inside notebooks/, not {name!r}")
    path = NOTEBOOKS / rel
    # A symlinked folder (or a symlinked parent) could point outside notebooks/,
    # so resolve before creating anything and check the result stays inside.
    try:
        path.resolve().relative_to(NOTEBOOKS.resolve())
    except ValueError:
        raise ValueError(f"out_dir() takes a folder name inside notebooks/, not {name!r}") from None
    path.mkdir(parents=True, exist_ok=True)
    return path


def show(path) -> str:
    """`path` relative to the repository root, with forward slashes, for printing.

    A relative `path` is taken relative to the working directory. Raises ValueError for a path
    outside the repository, so an absolute path is never returned."""
    p = Path(path)
    if not p.is_absolute():
        p = Path.cwd() / p
    p = p.resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        raise ValueError("show() only prints paths inside the repository") from None
