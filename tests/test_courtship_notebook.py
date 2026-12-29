"""Tests for strength-curve readout coverage in notebooks/courtship.ipynb.

`READOUTS` defines 9 courtship song targets: 4 descending (`pIP10-L/R`,
`pMP2-L/R`), 2 `vPR6` (`vPR6-L/R`), and 3 `vPR9` (`vPR9_a/b/c-M`, which move
via the two-step descending pathway). The strength-curve summary and plot in
Cell 15 must cover all `len(READOUTS)` targets rather than stopping at the
first 4 (stdout) or 6 (figure) and dropping `vPR9_a/b/c-M`.
"""
import ast
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "courtship.ipynb"


def test_strength_curve_prints_and_plots_all_nine_readouts(tmp_path):
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))

    # Lift READOUTS from Cell 3 and the strength-curve block from Cell 15.
    readouts = None
    for node in ast.parse("".join(nb["cells"][3]["source"])).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "READOUTS" for t in node.targets
        ):
            ns3 = {}
            exec(compile(ast.Module([node], []), str(NOTEBOOK), "exec"), ns3)
            readouts = ns3["READOUTS"]
            break
    assert readouts is not None and len(readouts) == 9

    tree15 = ast.parse("".join(nb["cells"][15]["source"]))
    start = next(
        i for i, node in enumerate(tree15.body)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "strengths" for t in node.targets)
    )

    plotted_labels = []

    class DummyAx:
        def errorbar(self, x, y, yerr=None, label=None, **kw):
            plotted_labels.append((label, list(x), list(y)))
        def axhline(self, *a, **kw): pass
        def set_xscale(self, *a, **kw): pass
        def set_xlabel(self, *a, **kw): pass
        def set_ylabel(self, *a, **kw): pass
        def legend(self, *a, **kw): pass
        def set_title(self, *a, **kw): pass

    class DummyFig:
        def tight_layout(self): pass
        def savefig(self, *a, **kw): pass

    class DummyPlt:
        @staticmethod
        def subplots(**kw):
            return DummyFig(), DummyAx()
        @staticmethod
        def show(): pass

    n_flies = 4
    blank = np.zeros((len(readouts), n_flies))

    def fake_condition(_brain, _cells, amount=0.8):
        rates = np.arange(1, len(readouts) + 1, dtype=float)[:, None] * amount * np.ones((1, n_flies))
        return rates, np.zeros_like(rates, dtype=int)

    ns = {
        "np": np,
        "READOUTS": readouts,
        "TOP": "pC1_14a",
        "brain": object(),
        "type_cells": {"pC1_14a": np.array([0])},
        "condition": fake_condition,
        "blank": blank,
        "BATCH": 2,
        "REPEATS": 2,
        "plt": DummyPlt,
        "OUT": tmp_path,
        "show": lambda p: str(p),
    }
    buf = io.StringIO()
    with redirect_stdout(buf):
        exec(compile(ast.Module(tree15.body[start:], []), str(NOTEBOOK), "exec"), ns)

    expected_labels = [f"{r[0]}-{r[1]}" for r in readouts]
    assert [lbl for lbl, _, _ in plotted_labels] == expected_labels
    first_line = buf.getvalue().splitlines()[0]
    for lbl in ("vPR9_a-M", "vPR9_b-M", "vPR9_c-M"):
        assert lbl in first_line
