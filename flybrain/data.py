"""Where the brain files live, and fetching them.

FlyBrain needs two files built from the MaleCNS v1.0 connectome: weights.npz (the signed,
normalized connection matrix) and brain.npz (cell types, sides, positions, readout groups,
eye layout). They are too big for the package, so the first FlyBrain() downloads a prebuilt
copy (~260 MB) into $FLY_DATA (default ~/fly-data). `flybrain build` makes the same files
from the original MaleCNS release instead.
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

# A blank FLY_DATA (an empty CI/Docker env entry) is unset, not the current
# directory: Path("") is ".", which would download the brain into the cwd.
DATA = Path(os.environ.get("FLY_DATA", "").strip() or Path.home() / "fly-data")

RELEASE_URL = os.environ.get("FLYBRAIN_DATA_URL",
                             "https://github.com/alextitonis/fly.ai/releases/download/brain-v1")

# sha256 of the prebuilt files (166,700 neurons, 25,582,938 connections)
FILES = {
    "brain.npz": "cc9bd1ecd00bd703a6fa648bc6ad145c93c7c1ee53debdcc9ce0d1f4305e6aca",
    "weights.npz": "c29919aa44069a271b1ee978abe05fa9bf6e45e4ba3e436e92b624ef1b5be40c",
}


def has_data(data: Path | str = DATA) -> bool:
    """True if both brain files are in `data`."""
    # is_file, not exists: a directory named brain.npz (an interrupted
    # extraction, a stray mkdir) is not the brain file, and reporting it as
    # present sends FlyBrain to np.load a directory instead of downloading.
    return all((Path(data) / name).is_file() for name in FILES)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def download(data: Path | str = DATA, url: str = RELEASE_URL, force: bool = False) -> Path:
    """Fetch the prebuilt brain files into `data`, checking their sha256.
    Files already there are kept unless force=True: a locally built file never
    matches the pinned release sha256, so a mismatch only warns and is never auto-replaced."""
    data = Path(data)
    data.mkdir(parents=True, exist_ok=True)
    # Preflight every target before fetching or replacing anything: if only
    # weights.npz is blocked, the run must not first download (or, under
    # force, replace) brain.npz and then abort. Same refusal
    # build.download_all makes for a directory named like a source: never
    # delete it, and never hash/replace it -- _sha256 on a directory dies
    # with a bare IsADirectoryError. lexists, not exists, so a dangling
    # symlink is refused too instead of being silently replaced.
    for name in FILES:
        target = data / name
        if target.is_symlink() and not target.exists():
            raise RuntimeError(f"{target} exists but is not a file; move it aside and re-run")
        if target.exists() and not target.is_file():
            raise RuntimeError(f"{target} exists but is not a file; move it aside and re-run")
    for name, expected in FILES.items():
        target = data / name
        if target.exists() and not force:
            if _sha256(target) != expected:
                print(f"flybrain: {target} differs from the prebuilt release; keeping it (it may be a local build). Run `flybrain download --force` to replace it.", file=sys.stderr)
            continue
        partial = None
        digest = hashlib.sha256()
        print(f"downloading {name}", file=sys.stderr)
        try:
            with (
                urllib.request.urlopen(f"{url.rstrip('/')}/{name}") as response,
                tempfile.NamedTemporaryFile(dir=data, prefix=f"{name}.", suffix=".part", delete=False) as out,
            ):
                partial = Path(out.name)
                total = int(response.headers.get("Content-Length") or 0)
                done = 0
                while chunk := response.read(1 << 20):
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if total:
                        print(f"\r  {done / 1e6:,.0f} / {total / 1e6:,.0f} MB", end="", file=sys.stderr)
            print(file=sys.stderr)
            if digest.hexdigest() != expected:
                raise RuntimeError(f"{name} from {url} has the wrong checksum; not using it")
            partial.replace(target)
        except OSError as e:
            raise RuntimeError(f"could not download {name} from {url}: {e}") from e
        finally:
            if partial is not None:
                partial.unlink(missing_ok=True)
    return data


def ensure_data(data: Path | str | None = None) -> Path:
    """The data folder, downloading the prebuilt brain first if it isn't there yet."""
    data = DATA if data is None else Path(data)
    if has_data(data):
        return data
    print(f"flybrain: no brain files in {data}; downloading the prebuilt brain (~260 MB, once)", file=sys.stderr)
    try:
        download(data)
    except RuntimeError as e:
        if "exists but is not a file" in str(e):
            raise
        raise FileNotFoundError(
            f"no brain files in {data} and the download failed ({e}). Build them from the MaleCNS "
            f"release instead: pip install \"flybrain[build]\" && flybrain build --data \"{data}\"") from e
    return data
