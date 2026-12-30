"""Regression test: grouped logistic CV with a single minority episode."""
import numpy as np

from flybrain.reservoir import Readout


def test_grouped_logistic_cv_with_one_minority_episode():
    # Episodes A and B are positive, C is the only negative episode, and the
    # label is constant within an episode (the documented grouped case). The
    # fold holding out C trains on positives only, so it was skipped and its
    # rows never entered the pooled out-of-fold predictions; the pooled rows
    # that remained were all positive, their AUC was NaN for every grid
    # point, and fit raised "cross-validation produced no score" on data with
    # both classes and a clean signal.
    rng = np.random.default_rng(1)
    y = np.array([1] * 40 + [0] * 20)
    groups = np.array(["A"] * 20 + ["B"] * 20 + ["C"] * 20)
    X = rng.normal(scale=0.1, size=(60, 10)).astype(np.float32)
    X[:, 0] += np.where(y == 1, 2.0, -2.0)

    r = Readout.fit(X, y, kind="logistic", groups=groups)
    assert np.isfinite(r.cv_score) and r.cv_score > 0.9


def test_grouped_logistic_cv_with_one_minority_positive_episode():
    # Mirror image: the single minority episode is the positive one.
    rng = np.random.default_rng(1)
    y = np.array([0] * 40 + [1] * 20)
    groups = np.array(["A"] * 20 + ["B"] * 20 + ["C"] * 20)
    X = rng.normal(scale=0.1, size=(60, 10)).astype(np.float32)
    X[:, 0] += np.where(y == 1, 2.0, -2.0)

    r = Readout.fit(X, y, kind="logistic", groups=groups)
    assert np.isfinite(r.cv_score) and r.cv_score > 0.9
