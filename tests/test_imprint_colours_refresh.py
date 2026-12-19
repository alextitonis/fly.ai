"""Colours scales the APL -> Kenyon-cell synapses in the brain's CSC wiring.

The deterministic path sums from a CSR snapshot taken at construction, and
the CUDA path from the uploaded matrix, so the gain only reaches those paths
if Colours refreshes the snapshot after mutating the wiring -- the same
contract flytalk.rewire and the scrambled controls already follow. Without
it, a deterministic brain silently keeps the unscaled APL input and the
Kenyon cells never get sparse.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

DRONE = Path(__file__).resolve().parents[1] / "drone"
sys.path.insert(0, str(DRONE))

APL, KCG, KCAB, KCA, MBON, VP, PN = 0, 1, 2, 3, 4, 5, 6
N = 8


@pytest.fixture(scope="module")
def colours_brain_dir(tmp_path_factory):
    """A tiny brain with the cells Colours looks for: one APL, visual and
    non-visual Kenyon cells, a non-KC APL target, and a visual projection
    neuron feeding a visual Kenyon cell."""
    from scipy import sparse

    folder = tmp_path_factory.mktemp("colours-brain")
    cell_type = np.array(
        ["APL", "KCg-d", "KCab-p", "KCa", "MBON", "LC", "PN", "filler"],
        dtype="<U16",
    )
    superclass = np.array(
        ["central", "kenyon", "kenyon", "kenyon", "output",
         "visual_projection", "olfactory", "cb_intrinsic"],
        dtype="<U24",
    )
    post, pre, w = [], [], []

    def connect(src, dst, weight):
        pre.append(src)
        post.append(dst)
        w.append(weight)

    connect(APL, KCG, -0.5)
    connect(APL, KCAB, -0.25)
    connect(APL, KCA, -0.1)
    connect(APL, MBON, -0.7)
    connect(VP, KCG, 0.3)
    connect(PN, KCG, 0.2)
    W = sparse.csr_matrix((np.array(w, np.float32), (post, pre)), shape=(N, N))

    sparse.save_npz(folder / "weights.npz", W, compressed=False)
    np.savez(
        folder / "brain.npz",
        ids=np.arange(N, dtype=np.int64),
        visual=np.array([VP], np.int32),
        azimuth=np.zeros(N, np.float32),
        cell_type=cell_type,
        side=np.array([""] * N, dtype="<U2"),
        superclass=superclass,
        positions=np.zeros((N, 3), np.float32),
    )
    return folder


def _apl_input(brain):
    return brain.synaptic_input(np.array([APL], dtype=np.int64))[:, 0]


def test_colours_gain_reaches_a_deterministic_brain(colours_brain_dir):
    pytest.importorskip("numba")
    from flybrain import FlyBrain
    from imprint import APL_GAIN, Colours

    brain = FlyBrain(data=colours_brain_dir, device="cpu", deterministic=True)
    assert _apl_input(brain)[KCG] == pytest.approx(-0.5)

    Colours(brain)

    after = _apl_input(brain)
    assert after[KCG] == pytest.approx(-0.5 * APL_GAIN)
    assert after[KCAB] == pytest.approx(-0.25 * APL_GAIN)
    assert after[KCA] == pytest.approx(-0.1 * APL_GAIN)
    assert after[MBON] == pytest.approx(-0.7), "only Kenyon-cell targets scale"

    vp_input = brain.synaptic_input(np.array([VP], dtype=np.int64))[:, 0]
    assert vp_input[KCG] == pytest.approx(0.3), "non-APL synapses are untouched"


def test_colours_gain_matches_the_default_cpu_path(colours_brain_dir):
    pytest.importorskip("numba")
    from flybrain import FlyBrain
    from imprint import Colours

    det = FlyBrain(data=colours_brain_dir, device="cpu", deterministic=True)
    Colours(det)
    default = FlyBrain(data=colours_brain_dir, device="cpu")
    Colours(default)

    np.testing.assert_allclose(_apl_input(det), _apl_input(default), atol=1e-6)
