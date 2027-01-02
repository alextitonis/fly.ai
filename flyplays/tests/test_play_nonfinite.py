import pytest
from flyplays.game import Game, State
from flyplays.runner import play

class _Game(Game):
    name = "stub"
    def start(self, seed):
        pass
    def tick(self, seconds):
        return State(alive=False, score=1.0)

def test_nonfinite_seconds_or_until_is_refused():
    for kw in ({"seconds": float("inf")}, {"seconds": float("nan")}, {"until": float("inf")}):
        with pytest.raises(ValueError):
            play(_Game(), fly=object(), **kw)
