"""The dock station's pads: six as they were, and the same station for a bigger fleet (#199)."""
import numpy as np

from autonomy.team import PAD_GAP, pad_offsets

# the six pads the station had, in the order they were used
SIX = [(0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (0, 2)]


def test_six_pads_are_unchanged():
    got = [tuple(np.round(p / PAD_GAP).astype(int)) for p in pad_offsets(6)]
    assert got == SIX


def test_seven_pads_do_not_raise():
    pads = pad_offsets(7)
    assert len(pads) == 7
    assert tuple(np.round(pads[6] / PAD_GAP).astype(int)) == (2, 1)


def test_no_pad_sits_on_another():
    for n in (1, 3, 6, 7, 9, 12, 20):
        pads = pad_offsets(n)
        assert len(pads) == n
        for i in range(n):
            for j in range(i + 1, n):
                assert np.linalg.norm(pads[i] - pads[j]) >= PAD_GAP - 1e-9, (n, i, j)


def test_pads_start_at_the_station_origin():
    assert tuple(pad_offsets(1)[0]) == (0.0, 0.0)


def test_zero_drones_is_refused_with_a_message():
    """--drones 0 used to reach fleet[0] and die on an IndexError."""
    for n in (0, -1):
        try:
            pad_offsets(n)
        except ValueError as e:
            assert "at least one" in str(e)
        else:
            raise AssertionError(f"pad_offsets({n}) should have refused")
