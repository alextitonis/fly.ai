"""sweep.py's optional setting count is validated instead of silently slicing the grid."""
from __future__ import annotations

import pytest

import sweep


def test_no_argument_runs_the_whole_grid():
    assert sweep.grid_count(["sweep.py"]) is None


def test_positive_count_is_kept():
    assert sweep.grid_count(["sweep.py", "3"]) == 3
    assert sweep.grid_count(["sweep.py", "1"]) == 1


@pytest.mark.parametrize("arg", ["0", "-1", "-13", "abc", "1.5"])
def test_bad_count_is_refused(arg):
    # "-1" used to slice from the end and run 12 of the 13 settings as if that
    # were the sweep; "0" printed the header and nothing else; "abc" raised a
    # bare ValueError traceback after the brain was loaded.
    with pytest.raises(SystemExit):
        sweep.grid_count(["sweep.py", arg])
