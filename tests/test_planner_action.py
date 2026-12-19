"""Regression test: Flight.act refuses an action outside 0/1/2 instead of flying a different turn.

planner.py imports the simulator at module level, so this pulls just the act()
method out of the source (as test_choose_hue_wrap.py does for Chooser.key) and
runs it against a fake sim that records the yaw it was stepped with.
"""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

_source = (Path(__file__).resolve().parent.parent / "drone" / "planner.py").read_text()
_tree = ast.parse(_source)
_act_fn = next(
    node
    for cls in _tree.body if isinstance(cls, ast.ClassDef) and cls.name == "Flight"
    for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "act"
)
_ns = {"DECISION_S": 0.2, "RAW_SPEED": 0.6, "YAW": 1.5, "CRASH_COST": 2.0}
exec(compile(ast.Module(body=[_act_fn], type_ignores=[]), "planner.act", "exec"), _ns)
act = _ns["act"]


class FakeSim:
    dt = 0.02
    eaten = 0
    crashed = False
    pos = (0.0, 0.0, 1.0)

    def __init__(self):
        self.yaws = []

    def step(self, forward, climb, yaw_rate):
        self.yaws.append(yaw_rate)


def _flight():
    return SimpleNamespace(sim=FakeSim(), flown_by_fly=False, ate=0, crashes=0)


def test_valid_actions_turn_as_documented():
    for action, yaw in ((0, 1.5), (1, 0.0), (2, -1.5)):
        fl = _flight()
        act(fl, action)
        assert fl.sim.yaws and set(fl.sim.yaws) == {yaw}


@pytest.mark.parametrize("action", [3, -1, 1.5, "left", None])
def test_out_of_domain_action_is_refused_before_stepping(action):
    fl = _flight()
    with pytest.raises(ValueError):
        act(fl, action)
    assert fl.sim.yaws == []
