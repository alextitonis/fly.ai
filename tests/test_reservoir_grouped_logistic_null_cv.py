"""Regression test for grouped logistic Readout.fit on silent/zero-component features."""
import numpy as np
import pytest

from flybrain.reservoir import Readout, auc


def test_grouped_logistic_cv_scores_chance_on_silent_population_and_picks_signal():
    # Ten episodes with alternating binary episode outcomes (pool=True in Readout.fit).
    groups = np.repeat(np.arange(10), 20)
    y = np.repeat(np.array([0, 1] * 5), 20)

    # Silent/steady readout population (0 kept PCA components): carries zero information,
    # so pooled out-of-fold AUC must be 0.5 (chance), not 1.0 from L-BFGS-B stopping
    # slightly short of prior_logit when starting from bias 0.0.
    X_silent = np.full((len(y), 4), 0.2, dtype=np.float32)
    r_silent = Readout.fit(X_silent, y, kind="logistic", groups=groups, components=(4,), lambdas=(0.1,))
    assert r_silent.components == 0
    assert r_silent.cv_score == pytest.approx(0.5)
    assert auc(y, r_silent.predict(X_silent)) == pytest.approx(0.5)

    # Model selection across k must pick a genuine noisy signal (~0.93 AUC) over a 0-component
    # sub-epsilon basis when comparing readouts or grid points.
    rng = np.random.default_rng(0)
    X_sig = np.full((len(y), 4), 0.2, dtype=np.float32)
    X_sig[:, 0] = (0.2 + 0.8 * (2 * y - 1) + rng.normal(0, 0.6, len(y))).astype(np.float32)
    r_sig = Readout.fit(X_sig, y, kind="logistic", groups=groups)
    assert r_sig.cv_score > 0.85
    assert r_sig.cv_score > r_silent.cv_score
