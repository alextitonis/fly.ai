"""pytest tests/test_count_arg.py -q -- count argument validation (issue #145).

Both sweep.py and inject.py slice their grid with the raw count argument.
Because Python slicing counts negative indices from the end, ``-1`` used to
silently run almost the whole grid and ``0`` ran nothing while exiting
successfully. parse_count() must reject those as a usage error (exit 2).
"""
import pytest

from inject import parse_count as inject_parse_count
from sweep import parse_count as sweep_parse_count

PARSE_COUNTS = [sweep_parse_count, inject_parse_count]


@pytest.mark.parametrize("parse_count", PARSE_COUNTS)
@pytest.mark.parametrize("raw", ["-1", "-12", "0", "abc", "3.5", "", "0x10"])
def test_rejects_non_positive_or_non_integer(parse_count, raw):
    with pytest.raises(SystemExit) as excinfo:
        parse_count(raw, 13)
    assert excinfo.value.code == 2


@pytest.mark.parametrize("parse_count", PARSE_COUNTS)
@pytest.mark.parametrize(
    "raw,total,expected",
    [
        ("1", 13, 1),
        ("3", 13, 3),
        ("13", 13, 13),
        ("99", 13, 13),  # larger than the grid: run the whole grid
        (None, 13, 13),  # no argument: run the whole grid
        ("2", 4, 2),
        ("4", 4, 4),
        ("99", 4, 4),
        (None, 4, 4),
    ],
)
def test_accepts_positive_count(parse_count, raw, total, expected):
    assert parse_count(raw, total) == expected


def test_usage_error_is_printed_to_stderr(capsys):
    with pytest.raises(SystemExit):
        sweep_parse_count("-1", 13)
    assert "usage:" in capsys.readouterr().err


def test_negative_count_would_have_run_almost_the_whole_grid():
    # Regression anchor for the reported bug: with 13 sweep settings, the old
    # code ran grid[:-1] (12 settings) for a count of -1.
    grid = list(range(13))
    assert len(grid[:-1]) == 12
    assert len(grid[:0]) == 0  # ...and 0 ran nothing while exiting 0
    with pytest.raises(SystemExit):
        sweep_parse_count("-1", len(grid))
    with pytest.raises(SystemExit):
        sweep_parse_count("0", len(grid))
