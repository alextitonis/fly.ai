"""Missing group labels must not leave rows out of cross-validation."""
import numpy as np
import pytest

from flybrain import Readout, folds


@pytest.mark.parametrize("groups", [
    np.array([0, np.nan, 1, 0, np.nan, 1]),
    np.array([0, np.nan, 1, 0, np.nan, 1], dtype=object),
    np.array(["a", np.nan, "b", "a", np.nan, "b"], dtype=object),
    np.array(["2024-01", "NaT", "2024-02", "2024-01", "NaT", "2024-02"], dtype="datetime64[M]"),
])
def test_missing_labels_form_one_held_out_group(groups):
    splits = list(folds(len(groups), groups))
    assert sorted(test.tolist() for _, test in splits) == [[0, 3], [1, 4], [2, 5]]
    for train, test in splits:
        np.testing.assert_array_equal(np.sort(np.r_[train, test]), np.arange(len(groups)))


def test_missing_group_scores_like_an_explicit_group():
    X = np.arange(6.0)[:, None]
    y = np.array([0, 1, 2, 3, 20, 30])
    explicit = Readout.fit(X, y, groups=[0, 0, 1, 1, 2, 2])
    missing = Readout.fit(X, y, groups=[0, 0, 1, 1, np.nan, np.nan])
    assert missing.cv_score == pytest.approx(explicit.cv_score)


def test_all_missing_labels_leave_no_training_group():
    assert list(folds(3, [np.nan] * 3)) == []
