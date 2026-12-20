import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import env


def test_best_proposal_scores_zero_cost():
    assert env.score_proposal([5, 9, 1], 1) == (0.0, True)


def test_wrong_proposal_costs_base_plus_gap():
    assert env.score_proposal([5, 9, 1], 2) == (-(5.0 + 8), False)


@pytest.mark.parametrize("compat,proposed", [
    ([5, 9, 1], -1), ([5, 9, 1], 3), ([5, 9, 1], True), ([5, 9, 1], 1.0),
    ([], 0), ([5, 99], 0), ([5, -1], 0), ([5, float("nan")], 0), ([5, 7.5], 0),
])
def test_refuses_what_it_cannot_score(compat, proposed):
    with pytest.raises(ValueError):
        env.score_proposal(compat, proposed)
