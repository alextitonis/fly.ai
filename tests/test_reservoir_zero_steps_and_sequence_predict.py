import numpy as np
from scipy import sparse
from flybrain.brain import FlyBrain
from flybrain.reservoir import Readout, Trace, run


def test_run_zero_steps_returns_empty_activity_matching_trace_shape(tmp_path):
    W = sparse.csr_matrix((4, 4), dtype=np.float32)
    sparse.save_npz(tmp_path / "weights.npz", W)
    np.savez(
        tmp_path / "brain.npz",
        visual=np.array([0], dtype=np.int32),
        azimuth=np.array([0.0], dtype=np.float32),
        cell_type=np.array(["T0", "T1", "T2", "T3"]),
        side=np.array(["L", "R", "L", "R"]),
        superclass=np.array(["central"] * 4),
    )
    brain = FlyBrain(data=tmp_path, batch=3, seed=0)
    act_mean = run(brain, 0, trace=Trace(brain, idx=[0, 2], aggregate="mean"))
    assert act_mean.shape == (0, 2) and act_mean.dtype == np.float32
    act_batch = run(brain, 0, trace=Trace(brain, idx=[0, 2], aggregate="batch"))
    assert act_batch.shape == (0, 2, 3) and act_batch.dtype == np.float32


def test_readout_predict_accepts_python_sequences():
    rng = np.random.default_rng(4)
    X = rng.normal(size=(30, 5))
    y = X[:, 0] * 2.0 - X[:, 1]
    ro = Readout.fit(X.tolist(), y.tolist(), kind="ridge", components=(None, 3))
    single_pred = ro.predict(X[0].tolist())
    batch_pred = ro.predict(X[:4].tolist())
    np.testing.assert_allclose(single_pred, ro.predict(X[0]))
    np.testing.assert_allclose(batch_pred, ro.predict(X[:4]))
