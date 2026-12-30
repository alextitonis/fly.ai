import numpy as np
from scipy import sparse
from flybrain.brain import FlyBrain


def _make_tiny_brain_dir(tmp_path, n=6):
    W = sparse.csr_matrix((n, n), dtype=np.float32)
    sparse.save_npz(tmp_path / "weights.npz", W)
    np.savez(
        tmp_path / "brain.npz",
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([0.0], dtype=np.float32),
        cell_type=np.array([f"T{i}" for i in range(n)]),
        side=np.array(["L"] * n),
        superclass=np.array(["central"] * n),
    )
    return tmp_path


def test_bool_mask_stimulate_and_inject_with_batched_per_fly_amounts(tmp_path):
    data = _make_tiny_brain_dir(tmp_path, n=6)
    brain = FlyBrain(data=data, batch=3, seed=0)
    brain.noise_hz = 0.0
    brain.tonic = 0.0
    mask = np.array([True, False, True, False, True, False])
    amounts = np.array([0.2, 0.4, 0.6], dtype=np.float32)

    brain.stimulate(mask, amounts)
    np.testing.assert_allclose(brain.v[[0, 2, 4]], np.broadcast_to(amounts, (3, 3)))
    np.testing.assert_allclose(brain.v[[1, 3, 5]], 0.0)

    brain.reset(0)
    fired = brain.step(inject=[(mask, [1.2, 0.3, 1.5])])
    assert list(fired[0]) == [0, 2, 4]
    assert list(fired[1]) == []
    assert list(fired[2]) == [0, 2, 4]


def test_bool_mask_wrong_length_raises_value_error(tmp_path):
    data = _make_tiny_brain_dir(tmp_path, n=5)
    brain = FlyBrain(data=data, batch=2, seed=0)
    try:
        brain.stimulate(np.array([True, False]), [0.5, 0.5])
    except ValueError as exc:
        assert "one entry per neuron (5)" in str(exc)
    else:
        raise AssertionError("expected ValueError for wrong-length boolean mask")
