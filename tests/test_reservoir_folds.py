"""flybrain.reservoir.folds: leave-one-group-out splits."""
import numpy as np

from flybrain.reservoir import folds


def test_folds_nan_group_is_its_own_fold():
    # A missing group label (NaN) is still a group: NaN != NaN made its test
    # fold empty and left the sample in every training fold, never tested.
    splits = [(train.tolist(), test.tolist())
              for train, test in folds(4, groups=np.array([0.0, 0.0, 1.0, np.nan]))]
    assert splits == [([2, 3], [0, 1]), ([0, 1, 3], [2]), ([0, 1, 2], [3])]
