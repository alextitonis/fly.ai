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

DATA = Path(os.environ.get("FLY_DATA", Path.home() / "fly-data"))

RELEASE_URL = os.environ.get("FLYBRAIN_DATA_URL",
                             "https://github.com/alextitonis/fly.ai/releases/download/brain-v1")

# sha256 of the prebuilt files (166,700 neurons, 25,582,938 connections)
FILES = {
    "brain.npz": "cc9bd1ecd00bd703a6fa648bc6ad145c93c7c1ee53debdcc9ce0d1f4305e6aca",
    "weights.npz": "c29919aa44069a271b1ee978abe05fa9bf6e45e4ba3e436e92b624ef1b5be40c",
}


def has_data(data: Path | str = DATA) -> bool:
    """True if both brain files are in `data`."""
    return all((Path(data) / name).exists() for name in FILES)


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
    # brain.npz and weights.npz are a matched pair from one release, so stage
    # every file that needs downloading and verify all of them before
    # publishing any: if a later file fails, publishing an earlier one first
    # would leave a new brain beside old weights, which ensure_data() then
    # trusts as-is (it only checks that both files exist).
    staged: list[tuple[Path, Path]] = []
    try:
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
                staged.append((partial, target))
                partial = None
            except OSError as e:
                raise RuntimeError(f"could not download {name} from {url}: {e}") from e
            finally:
                if partial is not None:
                    partial.unlink(missing_ok=True)
        for partial, target in staged:
            try:
                partial.replace(target)
            except OSError as e:
                raise RuntimeError(f"could not download {target.name} from {url}: {e}") from e
    finally:
        for partial, _ in staged:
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
        raise FileNotFoundError(
            f"no brain files in {data} and the download failed ({e}). Build them from the MaleCNS "
            f"release instead: pip install \"flybrain[build]\" && flybrain build --data \"{data}\"") from e
    return data
