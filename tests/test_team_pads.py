"""pytest tests/test_team_pads.py -q -- drone/autonomy/team.py: `run_team
--drones 7` crashed with IndexError because `pad_offsets` only knew six
pads, and `--drones 0` died later on `fleet[0]` in `run()` (issue #199).

The grid now extends past six pads (diagonal sweep, first six unchanged)
and a fleet below one drone is refused with a clear error.
"""
import pytest

from drone.autonomy.team import PAD_GAP, pad_offsets

FIRST_SIX = [(0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (0, 2)]


def _xy(offsets):
    return [tuple((o / PAD_GAP).astype(int)) for o in offsets]


def test_first_six_pads_unchanged():
    assert _xy(pad_offsets(6)) == FIRST_SIX


def test_pad_offsets_seven_no_crash():
    got = _xy(pad_offsets(7))
    assert len(got) == 7
    assert got[:6] == FIRST_SIX
    assert len(set(got)) == 7


def test_pad_offsets_many_are_distinct_and_on_grid():
    got = _xy(pad_offsets(20))
    assert len(got) == 20 and len(set(got)) == 20
    assert all(x >= 0 and y >= 0 for x, y in got)


def test_pad_offsets_zero_is_empty():
    assert pad_offsets(0) == []


def test_pad_offsets_negative_raises():
    with pytest.raises(ValueError):
        pad_offsets(-1)
