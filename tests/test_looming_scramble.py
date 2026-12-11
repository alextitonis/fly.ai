from pathlib import Path
import sys

import numpy as np

NOTEBOOKS_DIR = Path(__file__).resolve().parents[1] / "notebooks"
if str(NOTEBOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(NOTEBOOKS_DIR))

from looming_escape.scramble import scramble_csc


def test_scramble_preserves_postsynaptic_abs_weight_totals_without_bad_pairs():
    # Five source columns with a sparse directed cycle and mixed edge signs.
    indptr = np.array([0, 2, 4, 6, 8, 10])
    indices = np.array([1, 2, 2, 3, 3, 4, 4, 0, 0, 1])
    weights = np.array([1., -2., 4., -5., 7., -8., 10., -11., 13., -14.])
    sources = np.repeat(np.arange(5), np.diff(indptr))
    before = np.bincount(indices, weights=np.abs(weights), minlength=5)

    _, repaired_targets, repaired_weights, _ = scramble_csc(
        indptr, indices, weights, seed=7
    )

    after = np.bincount(repaired_targets, weights=np.abs(repaired_weights), minlength=5)
    pairs = np.column_stack((sources, repaired_targets))
    assert np.allclose(after, before, rtol=1e-12, atol=1e-12)
    assert not np.any(sources == repaired_targets)
    assert len(np.unique(pairs, axis=0)) == len(pairs)
    assert np.array_equal(np.sign(repaired_weights), np.sign(weights))


def test_paired_deltas_csv_reproduces_notebook_p_values():
    # paired_deltas.csv must carry full float precision: the deltas are rational
    # multiples, so the exact sign-flip enumeration has exact ties that a
    # 10-significant-digit rounding breaks (intact dLC4 R read p=0.98083 from
    # the rounded CSV instead of the notebook's 1.0).
    import csv

    def exact_p(diffs):
        diffs = np.asarray(diffs, float)
        observed = abs(diffs.mean())
        if observed <= 1e-15:
            return 1.0
        idx = np.arange(1 << len(diffs), dtype=np.uint32)[:, None]
        signs = np.where((idx >> np.arange(len(diffs), dtype=np.uint32)) & 1, 1.0, -1.0)
        return float(np.mean(np.abs(signs @ diffs / len(diffs)) >= observed - 1e-12))

    rows = list(csv.DictReader(open(NOTEBOOKS_DIR / "looming_escape" / "paired_deltas.csv", encoding="utf-8")))
    for conn, outcome, expected in [
        ("intact", "ΔLC4 R", 1.0),
        ("scrambled", "ΔLC4 R", 3868 / 65536),
        ("intact_minus_scrambled", "ΔLPLC2 R", 608 / 65536),
    ]:
        diffs = [float(r["paired_expand_minus_blank"]) for r in rows
                 if r["connectome"] == conn and r["outcome"] == outcome]
        assert len(diffs) == 16
        assert exact_p(diffs) == expected
