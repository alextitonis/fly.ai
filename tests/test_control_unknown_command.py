"""An unknown velocity command must hover, not send NaN to the motors for good.

`np.clip` passes NaN through, so one unknown forward/climb/yaw/left command
used to make every actuator output NaN, and an unknown climb or dt poisoned
`z_target` permanently: every later, ordinary call still computed NaN thrust.
An unknown command is no command on that axis; an unknown step moves the
height target nowhere.
"""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np

_PATH = Path(__file__).resolve().parents[1] / "drone" / "sim" / "control.py"
_spec = importlib.util.spec_from_file_location("sim_control_under_test", _PATH)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
Controller = _mod.Controller


def _controller():
    model = SimpleNamespace(
        body=lambda name: SimpleNamespace(mass=np.array([0.03])),
        actuator_gear=np.array([[0,0,1,0,0,0],[0,0,0,1,0,0],[0,0,0,0,1,0],[0,0,0,0,0,1]], float),
        actuator_ctrlrange=np.tile(np.array([[-10.0, 10.0]]), (4, 1)),
    )
    return Controller(model)


def _data():
    return SimpleNamespace(
        xpos=np.array([[0.0, 0.0, 1.0]]),
        cvel=np.zeros((1, 6)),
        xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
        qvel=np.zeros(6),
    )


def test_unknown_command_hovers_and_does_not_poison_the_height_target():
    hover = _controller()(_data(), 0, 0.0, 0.0, 0.0, 0.02)
    assert np.isfinite(hover).all()                 # ordinary control
    for bad in (math.nan, math.inf, -math.inf, None, "fast", 10 ** 400):
        for axis in range(5):
            cmd = [0.0, 0.0, 0.0, 0.02]
            left = 0.0
            if axis < 4:
                cmd[axis] = bad
            else:
                left = bad
            ctl = _controller()
            out = ctl(_data(), 0, *cmd, left=left)
            assert np.isfinite(out).all(), (bad, axis, out)
            assert math.isfinite(ctl.z_target), (bad, axis)
            # the next ordinary call still flies: nothing was poisoned
            assert np.isfinite(ctl(_data(), 0, 0.5, 0.5, 0.0, 0.02)).all()


def test_unknown_reset_height_keeps_the_target_and_ordinary_commands_still_move_it():
    ctl = _controller()
    ctl.reset(1.5)
    for bad in (math.nan, math.inf, None):
        ctl.reset(bad)
        assert ctl.z_target == 1.5
    ctl(_data(), 0, 0.0, 1.0, 0.0, 0.5)
    assert ctl.z_target == 2.0                      # ordinary climb still integrates
    ctl(_data(), 0, 0.0, 1.0, 0.0, math.inf)        # an unknown step moves it nowhere
    assert ctl.z_target == 2.0
