"""Regression tests for circular 8-wedge FWHM in notebooks/heading_bump.ipynb."""
import ast
import json
from pathlib import Path

import numpy as np
import pytest

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "heading_bump.ipynb"


def notebook_fwhm():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.FunctionDef) and node.name == "fwhm":
                ns = {"np": np}
                exec(compile(ast.Module([node], []), str(NOTEBOOK), "exec"), ns)
                return ns["fwhm"]
    raise AssertionError("fwhm not found in heading_bump.ipynb")


def test_fwhm_wraps_fourth_clockwise_segment_and_preserves_mirror_symmetry():
    fwhm = notebook_fwhm()

    # Counter-clockwise-skewed bump vs its exact clockwise mirror reflection around wedge 4:
    # the clockwise flank crosses half-max (1.5) on segment 7 -> 0 (1.6 -> 0.0).
    p_ccw = np.array([0.0, 1.6, 2.0, 2.5, 3.0, 1.0, 0.0, 0.0])
    p_cw = np.array([0.0, 0.0, 0.0, 1.0, 3.0, 2.5, 2.0, 1.6])
    assert fwhm(p_ccw) == pytest.approx(3.8125)
    assert fwhm(p_cw) == pytest.approx(3.8125)

    # Wide symmetric unimodal bump whose trough sits at the antipode (wedge 0):
    # half = 1.5, left crosses at 0.75, right crosses at 7.25 -> FWHM = 6.5 wedges (not 8.0).
    p_sym = np.array([0.0, 2.0, 2.0, 2.0, 3.0, 2.0, 2.0, 2.0])
    for shift in range(8):
        assert fwhm(np.roll(p_sym, shift)) == pytest.approx(6.5)
