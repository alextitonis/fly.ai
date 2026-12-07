"""Regression tests for drone/imprint.py (issue #248)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

DRONE_DIR = Path(__file__).resolve().parent.parent / "drone"
if str(DRONE_DIR) not in sys.path:
    sys.path.insert(0, str(DRONE_DIR))

import imprint  # noqa: E402


def _make_fake_brain() -> SimpleNamespace:
    # 0: visual_projection -> 1 (KCg-d)
    # 1: KCg-d
    # 2: APL -> 1 (KCg-d), 3 (other)
    # 3: other
    cell_type = np.array(["VPN", "KCg-d", "APL", "OTHER"])
    superclass = np.array(["visual_projection", "intrinsic", "intrinsic", "intrinsic"])
    indptr = np.array([0, 1, 1, 3, 3], dtype=np.int32)
    indices = np.array([1, 1, 3], dtype=np.int32)
    weights = np.array([1.0, -2.0, -3.0], dtype=np.float32)
    return SimpleNamespace(
        n=len(cell_type),
        cell_type=cell_type,
        superclass=superclass,
        indptr=indptr,
        indices=indices,
        weights=weights,
    )


def test_colours_apl_gain_is_idempotent_across_constructions() -> None:
    brain = _make_fake_brain()
    orig = brain.weights.copy()

    imprint.Colours(brain)
    expected = orig.copy()
    expected[1] *= np.float32(imprint.APL_GAIN)
    assert np.allclose(brain.weights, expected)

    # Constructing a second Colours on the same brain must not re-multiply APL weights
    imprint.Colours(brain)
    assert np.allclose(brain.weights, expected)
