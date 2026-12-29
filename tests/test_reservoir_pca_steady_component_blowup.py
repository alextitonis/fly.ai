"""Regression test for sub-epsilon steady PCA components in flybrain.reservoir.bases_for."""
import numpy as np

from flybrain.reservoir import Readout, bases_for, project


def test_pca_readout_drops_sub_epsilon_decayed_float32_components():
    # A readout population that is steady/silent during training except for a
    # decayed pre-trial trace residual (~1e-7 <= 1e-6) has s[0] > 0, so the
    # relative SVD rank threshold kept the 1e-7 direction and standardised by
    # sd + 1e-6 (~1.1e-6), blowing up one new test spike (+1.0) to ~383,000.
    y = np.tile([0.0, 1.0], 100)
    X = np.full((len(y), 51), 0.1, dtype=np.float32)
    X[:, -1] = (0.1 + 1e-7 * (2 * y - 1)).astype(np.float32)

    basis = bases_for(X, [5])[5]
    assert basis[1].shape == (51, 0)

    r = Readout.fit(X, y, kind="ridge", components=(5,), lambdas=(0.1,))
    assert r.components == 0
    x_spike = np.full(51, 0.1, dtype=np.float32)
    x_spike[-1] = 1.1
    assert abs(float(r.predict(x_spike))) < 10.0


def test_pca_readout_drops_sub_epsilon_components_on_float64_promoted_traces():
    # Callers that pass float64 arrays (e.g. np.asarray(traces, float)) have
    # float64 SVD eps (~2.2e-16), so a 5e-7 residual alongside an active neuron
    # (sd ~0.5) passed the relative rank filter and blew up one new spike to ~525,000.
    rng = np.random.default_rng(0)
    y = np.tile([0.0, 1.0], 100)
    X = np.full((len(y), 52), 0.1, dtype=np.float64)
    X[:, 0] = rng.normal(0.5, 0.5, len(y))
    X[:, 1] = 0.1 + 5e-7 * (2 * y - 1)

    r = Readout.fit(X, y, kind="ridge", components=(5,), lambdas=(0.1,))
    assert r.components == 1
    x_spike = np.full(52, 0.1, dtype=np.float64)
    x_spike[0] = 0.5
    x_spike[1] = 1.1
    assert abs(float(r.predict(x_spike))) < 10.0
    assert np.abs(project(r.basis, x_spike[None])).max() < 10.0
