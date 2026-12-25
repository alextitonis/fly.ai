"""valentfly Encoder seat addressing (no connectome needed: a stub brain)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "valentfly"))

from encode import Encoder  # noqa: E402


class StubBrain:
    superclass = None

    def __init__(self):
        self.cell_type = np.array([f"ORN_{c}" for c in "ABCDE" for _ in range(20)])

    def cells(self, types, side=None):
        return np.flatnonzero(np.isin(self.cell_type, types))


def test_stimulate_refuses_a_seat_that_would_wrap():
    enc = Encoder(StubBrain(), 5)
    with pytest.raises(ValueError, match="seat"):
        enc.stimulate(-1, 1.0)          # used to stimulate the last candidate
    with pytest.raises(ValueError, match="seat"):
        enc.stimulate(5, 1.0)
    idx, amount = enc.stimulate(0, 1.0)
    assert len(idx) == 20 and amount == 1.0
