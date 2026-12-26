"""Find settings where vision actually reaches the motor neurons.

For each (tonic, gain, eye_gain) setting, show the fly a blank field and an
object looming on the LEFT or RIGHT, and measure firing rates station by
station along the looming-escape pathway:

    photoreceptors -> lamina L1 -> LC4 / LPLC2 (looming detectors) -> DNp01 (jump)
                                                  ...and DNa02 (steering)

A setting is useful if looming raises the downstream stations above blank,
more on the stimulated side.
"""
from __future__ import annotations

import itertools
import sys

import numpy as np

from flybrain import FlyBrain
from flybrain.eyes import Eyes, blob_for

SECONDS = 2.0
STATIONS = ["R1-6", "L1", "LC4", "LPLC2", "DNp01", "DNa02", "MDN", "DNg100"]


def sides(brain: FlyBrain) -> np.ndarray:
    side = np.asarray(getattr(brain, "side", None))
    n = getattr(brain, "n", None)
    if side.ndim != 1 or len(side) == 0 or (isinstance(n, (int, np.integer)) and len(side) != n):
        raise ValueError(f"brain side must be a non-empty 1-D array matching n={n!r}, not shape {side.shape}")
    # brain.npz's side (build.py: somaSide, else rootSide, upper-cased): the same as the raw annotations gave
    return side.astype(str)


def run(brain, scene, groups, seed=64):
    dt, n = getattr(brain, "dt", None), getattr(brain, "n", None)
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0 or not callable(scene) \
            or not isinstance(dt, (int, float)) or isinstance(dt, bool) or dt != dt or abs(dt) == float("inf") or dt <= 0 \
            or isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n <= 0 \
            or not isinstance(groups, dict) or not groups or any(
                not isinstance(k, str) or not k or len(np.asarray(idx)) == 0
                or not np.issubdtype(np.asarray(idx).dtype, np.integer)
                or np.any(np.asarray(idx) < 0) or np.any(np.asarray(idx) >= n) for k, idx in groups.items()):
        raise ValueError(f"malformed sweep input: seed={seed!r}, scene={scene!r}, dt={dt!r}, groups={groups!r}")
    brain.reset(seed)
    eyes = Eyes(brain.azimuth)
    counts = {k: 0 for k in groups}
    steps = int(SECONDS / brain.dt)
    warm = int(0.5 / brain.dt)
    total = 0
    for s in range(steps):
        blobs = scene(s * brain.dt)
        if not isinstance(blobs, (list, tuple)):
            raise ValueError(f"scene must return a list of blobs, not {blobs!r}")
        fired = brain.step(eyes.drive(blobs))
        if s >= warm:
            total += len(fired)
            hit = np.zeros(brain.n, bool)
            hit[fired] = True
            for k, idx in groups.items():
                counts[k] += hit[idx].sum()
    window = (steps - warm) * brain.dt
    rates = {k: counts[k] / max(len(groups[k]), 1) / window for k in groups}
    return rates, total / brain.n / window


def main():
    brain = FlyBrain()
    side = sides(brain)
    groups = {}
    for st in STATIONS:
        for s in "LR":
            groups[f"{st}_{s}"] = np.flatnonzero((brain.cell_type == st) & (side == s))
    print("neurons per station:", {k: len(v) for k, v in groups.items() if k.endswith("_L")})

    scenes = {
        "blank": lambda t: [],
        "loomL": lambda t: [blob_for(-110 + 45 * t, 30, 0.9)],
        "loomR": lambda t: [blob_for(110 - 45 * t, 30, 0.9)],
    }
    grid = [(0.18, 1.5, 0.62)] + list(itertools.product([0.10, 0.05], [1.5, 4.0, 8.0], [0.62, 2.0]))
    if len(sys.argv) > 1:
        grid = grid[: int(sys.argv[1])]
    print(f"{'tonic gain eye':15s} {'Hz/cell':>7s} | " + " ".join(f"{st:>13s}" for st in STATIONS))
    print(f"{'':15s} {'':7s} | " + " ".join(f"{'Lloom - blank':>13s}" for _ in STATIONS))
    for tonic, gain, eye_gain in grid:
        brain.tonic, brain.gain, brain.eye_gain = tonic, gain, eye_gain
        res = {name: run(brain, sc, groups) for name, sc in scenes.items()}
        overall = res["blank"][1]
        cells = []
        for st in STATIONS:
            # Effect of a LEFT loom on the left vs right copy of each station ("L/R").
            dL = res["loomL"][0][f"{st}_L"] - res["blank"][0][f"{st}_L"]
            dR = res["loomL"][0][f"{st}_R"] - res["blank"][0][f"{st}_R"]
            cells.append(f"{dL:+6.1f}/{dR:+6.1f}")
        print(f"{tonic:.2f} {gain:4.1f} {eye_gain:4.2f}  {overall:7.2f} | " + " ".join(f"{c:>13s}" for c in cells), flush=True)
        base = " ".join(f"{res['blank'][0][f'{st}_L']:5.1f}" for st in STATIONS)
        print(f"{'':15s} {'blank L-side rates:':>7s} {base}", flush=True)


if __name__ == "__main__":
    main()
