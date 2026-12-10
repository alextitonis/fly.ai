"""Regression tests for the simulated dock station's tree clearance."""

import math
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("drones", range(1, 13))
def test_build_clears_every_pad_before_generating_forest(monkeypatch, drones):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "drone"))
    from autonomy import run_team

    offsets = run_team.pad_offsets(drones)
    far = max(math.hypot(*offset) for offset in offsets)
    forest = run_team.sim_backend.forest
    monkeypatch.setattr(forest, "CLEAR", 0.0)

    class StopBeforeSimulation(Exception):
        pass

    def check_clearance(seed):
        assert forest.CLEAR > far
        if drones <= 4:
            assert forest.CLEAR == run_team.CLEAR_STATION
        else:
            assert forest.CLEAR == pytest.approx(far + run_team.PAD_GAP)
        raise StopBeforeSimulation

    monkeypatch.setattr(run_team, "PatrolWorld", check_clearance)
    with pytest.raises(StopBeforeSimulation):
        run_team.build(0, SimpleNamespace(seed=9900), offsets, None)
