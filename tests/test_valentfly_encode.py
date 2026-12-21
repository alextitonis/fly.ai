"""pytest tests/test_valentfly_encode.py -q -- valentfly/encode.py seat selection."""
import sys
from pathlib import Path

import numpy as np
import pytest

_VALENTFLY = Path(__file__).resolve().parent.parent / "valentfly"
if str(_VALENTFLY) not in sys.path:
    sys.path.insert(0, str(_VALENTFLY))

from encode import Encoder  # noqa: E402


class _Brain:
    superclass = None

    def __init__(self):
        self.cell_type = np.array(["ORN_A"] * 20 + ["ORN_B"] * 20 + ["ORN_C"] * 20)

    def cells(self, types):
        return np.flatnonzero(np.isin(self.cell_type, types))


def test_stimulate_refuses_a_seat_that_would_wrap_to_another_candidate():
    enc = Encoder(_Brain(), 2)
    idx, amount = enc.stimulate(0, 0.5)
    assert amount == 0.5 and len(idx) == 20
    for seat in (-1, 2, True):
        with pytest.raises(ValueError, match="candidate seat"):
            enc.stimulate(seat, 0.5)
