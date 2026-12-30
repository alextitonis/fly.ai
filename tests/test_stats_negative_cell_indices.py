import numpy as np
from scipy import sparse
from flybrain.brain import FlyBrain
from flybrain.stats import paired_runs


def test_paired_runs_negative_cell_index_matches_canonical_neuron(tmp_path):
    n = 5
    W = sparse.csr_matrix((n, n), dtype=np.float32)
    sparse.save_npz(tmp_path / "weights.npz", W)
    np.savez(
        tmp_path / "brain.npz",
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([0.0], dtype=np.float32),
        cell_type=np.array([f"C{i}" for i in range(n)]),
        side=np.array(["L"] * n),
        superclass=np.array(["central"] * n),
    )
    brain = FlyBrain(data=tmp_path, batch=1, seed=0)
    # Drive the last neuron (index 4 == -1) above threshold every step
    res = paired_runs(brain, stim=[([4], 1.5)], blank=[], seeds=[0, 1], steps=6, settle_s=0.0, cells=[-1, 4])
    # Both entries refer to neuron 4 and must report identical non-zero firing rates
    assert np.all(res.stim[:, 0] > 0)
    np.testing.assert_allclose(res.stim[:, 0], res.stim[:, 1])
    np.testing.assert_array_equal(res.cells, np.array([4, 4]))


def test_paired_runs_out_of_bounds_cell_raises_index_error(tmp_path):
    n = 4
    W = sparse.csr_matrix((n, n), dtype=np.float32)
    sparse.save_npz(tmp_path / "weights.npz", W)
    np.savez(
        tmp_path / "brain.npz",
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([0.0], dtype=np.float32),
        cell_type=np.array([f"C{i}" for i in range(n)]),
        side=np.array(["L"] * n),
        superclass=np.array(["central"] * n),
    )
    brain = FlyBrain(data=tmp_path, batch=1, seed=0)
    try:
        paired_runs(brain, stim=[], blank=[], seeds=[0], steps=6, settle_s=0.0, cells=[4])
    except IndexError:
        pass
    else:
        raise AssertionError("expected IndexError for out-of-range cell index")
