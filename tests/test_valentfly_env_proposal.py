import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "valentfly"))
import pytest
import env

def test_negative_seat_is_refused():
    assert env.score_proposal([1, 9, 3], 1) == (0.0, True)
    assert env.score_proposal([1, 9, 3], 0)[1] is False
    for proposed in (-1, 3):
        with pytest.raises(ValueError):
            env.score_proposal([1, 9, 3], proposed)
