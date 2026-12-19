"""Regression test: Colours.look counts spikes at batch=1 as well as batch>1.

FlyBrain.step returns one flat array at batch 1 and a list per fly above it;
look() enumerated the return value, which at batch 1 walks the fired neurons
and indexes counts by their position (novel.py --flies 1 died on the second
spike of a step). imprint.py imports the whole drone stack at module level,
so this pulls the Colours class out of the source (as test_choose_hue_wrap.py
does) and drives it with a scripted fake brain.
"""
from __future__ import annotations

import ast
from pathlib import Path

import numpy as np

_source = (Path(__file__).resolve().parent.parent / "drone" / "imprint.py").read_text()
_tree = ast.parse(_source)
_cls = next(n for n in _tree.body if isinstance(n, ast.ClassDef) and n.name == "Colours")
_ns = {"np": np, "DRIVE": 2.0, "TUNING": 1, "WARM": 2, "STIM": 3, "KC_OFFSET": -0.2,
       "FlyBrain": object}   # annotation on Colours.__init__, evaluated at class creation
exec(compile(ast.Module(body=[_cls], type_ignores=[]), "imprint.Colours", "exec"), _ns)
Colours = _ns["Colours"]


class FakeBrain:
    def __init__(self, batch, script):
        self.batch = batch
        self.v = np.zeros((12, batch), np.float32)
        self.script = list(script)

    def reset(self, seed=None):
        pass

    def step(self, inject=()):
        return self.script.pop(0)


def _colours(brain):
    c = Colours.__new__(Colours)
    c.brain = brain
    c.kc = np.array([3, 5, 8])
    c.all_kc = c.kc
    c.cells = np.array([0, 1])
    c.pref = np.array([0.0, 180.0])
    c.where = np.full(12, -1)
    c.where[c.kc] = np.arange(len(c.kc))
    return c


def test_look_counts_at_batch_1():
    empty = np.array([], dtype=int)
    script = [empty, empty,                                  # WARM
              np.array([3, 5, 1]), np.array([8]), empty]     # STIM: flat arrays
    counts = _colours(FakeBrain(1, script)).look(0.0, seed=0)
    assert counts.shape == (1, 3)
    assert counts.tolist() == [[1.0, 1.0, 1.0]]


def test_look_counts_at_batch_3_unchanged():
    e = np.array([], dtype=int)
    script = [[e, e, e], [e, e, e],
              [np.array([3, 8]), np.array([5]), np.array([3, 5, 8, 2])],
              [np.array([5]), e, np.array([8])],
              [e, e, e]]
    counts = _colours(FakeBrain(3, script)).look(0.0, seed=0)
    assert counts.tolist() == [[1.0, 1.0, 1.0], [0.0, 1.0, 0.0], [1.0, 1.0, 2.0]]
