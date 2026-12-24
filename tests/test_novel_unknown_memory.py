"""An unknown look or outcome must not poison the novelty memory.

Memory.teach() added VALUE_LR * dopamine * unit(counts) straight into the
good weights and stored the look: one NaN/inf count, or an unknown dopamine,
turned the weights (and every later familiar/value reading) NaN for good, and
word() called an infinite familiar reading a trained colour. An unknown
count is no count, an unknown outcome teaches nothing, and an unknown
reading is a new colour.
"""
from __future__ import annotations

import importlib.util
import math
import sys
import types
from pathlib import Path

import numpy as np

# novel.py imports the brain and its neighbours at module level; Memory and
# word() need none of it.
for _name in ("events", "flybrain", "flytalk", "imprint"):
    _stub = types.ModuleType(_name)
    _stub.Events = object
    _stub.FlyBrain = object
    _stub.rewire = lambda *args, **kwargs: None
    _stub.A, _stub.B, _stub.ROUNDS, _stub.Colours = 0.0, 180.0, 1, object
    sys.modules.setdefault(_name, _stub)

_spec = importlib.util.spec_from_file_location(
    "novel", Path(__file__).resolve().parents[1] / "drone" / "novel.py"
)
novel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(novel)

LOOK = np.array([[3.0, 4.0, 0.0, 0.0]])


def test_unknown_outcome_teaches_nothing_and_memory_survives():
    mem = novel.Memory(1, 4)
    mem.teach(LOOK, 1.0)
    familiar, value = mem.read(LOOK)
    assert familiar[0] > 0.99 and value[0] > novel.SURE
    assert novel.word(float(familiar[0]), float(value[0])) == "trained_colour"
    for dopamine in (math.nan, math.inf, -math.inf, None, "reward", 10**400):
        mem.teach(LOOK, dopamine)
        familiar, value = mem.read(LOOK)
        assert np.isfinite(familiar).all() and np.isfinite(value).all(), (dopamine, familiar, value)
        assert familiar[0] > 0.99 and value[0] > novel.SURE, (dopamine, familiar, value)


def test_unknown_counts_neither_poison_nor_read_as_familiar():
    mem = novel.Memory(1, 4)
    mem.teach(LOOK, 1.0)
    for counts in (
        np.array([[math.nan, math.nan, 0.0, 0.0]]),
        np.array([[math.inf, 0.0, 0.0, 0.0]]),
        np.array([[None, "x", 0, 0]], dtype=object),
    ):
        mem.teach(counts, 1.0)
        familiar, value = mem.read(counts)
        assert np.isfinite(familiar).all() and np.isfinite(value).all(), (counts, familiar, value)
        assert familiar[0] == 0.0 and value[0] == 0.0, (counts, familiar, value)
        # The trained look still reads as itself afterwards.
        familiar, value = mem.read(LOOK)
        assert familiar[0] > 0.99 and value[0] > novel.SURE, (counts, familiar, value)
    # An unseen ordinary look is still new, not familiar.
    familiar, value = mem.read(np.array([[0.0, 0.0, 3.0, 4.0]]))
    assert familiar[0] == 0.0 and novel.word(float(familiar[0]), float(value[0])) == "new_colour"


def test_unknown_reading_is_a_new_colour():
    for familiar, value in (
        (math.nan, 1.0), (math.inf, 1.0), (0.95, math.inf), (0.95, -math.inf),
        (None, 1.0), (0.95, "good"),
    ):
        assert novel.word(familiar, value) == "new_colour", (familiar, value)
    # Ordinary controls are unchanged.
    assert novel.word(0.95, 0.5) == "trained_colour"
    assert novel.word(0.95, -0.5) == "avoid_colour"
    assert novel.word(0.5, 0.5) == "new_colour"
