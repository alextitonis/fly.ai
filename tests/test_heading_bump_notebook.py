"""Tests for the ring spectrum in notebooks/heading_bump.ipynb.

The notebook is the source of truth, so `spectrum` is lifted out of its
cells rather than copied here.
"""
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "heading_bump.ipynb"


def notebook_spectrum():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.FunctionDef) and node.name == "spectrum":
                namespace = {"np": np, "pd": pd}
                exec(compile(ast.Module([node], []), str(NOTEBOOK), "exec"), namespace)
                return namespace["spectrum"]
    raise AssertionError("spectrum not found in heading_bump.ipynb")


def test_share_at_dominant_counts_both_signs_of_a_frequency():
    # Dominant eigenvector 1 + cos(2*pi*j/16): its power splits between
    # frequency 0 (share 2/3) and frequencies +-1 together (share 1/3).
    # Counting only the +1 bin overstates the frequency-0 share as 0.8.
    j = np.arange(16)
    v = 1.0 + np.cos(2 * np.pi * j / 16)
    spectrum = notebook_spectrum()
    row = spectrum(np.outer(v, v), k=1).iloc[0]
    assert row["freq_cycles_per_ring"] == 0
    assert abs(row["share_at_dominant"] - 2 / 3) < 1e-12


def test_share_at_dominant_sees_a_negative_frequency_eigenvector():
    # A complex eigenvector winding the other way, exp(-2*pi*i*j/16), has
    # all its power at frequency -1 (FFT bin 15): one cycle per ring,
    # share 1. Dropping bins above 8 reports some other frequency instead.
    j = np.arange(16)
    v = np.exp(-2j * np.pi * j / 16)
    spectrum = notebook_spectrum()
    row = spectrum(np.outer(v, v.conj()), k=1).iloc[0]
    assert row["freq_cycles_per_ring"] == 1
    assert abs(row["share_at_dominant"] - 1.0) < 1e-12


def notebook_fwhm():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.FunctionDef) and node.name == "fwhm":
                namespace = {"np": np}
                exec(compile(ast.Module([node], []), str(NOTEBOOK), "exec"), namespace)
                return namespace["fwhm"]
    raise AssertionError("fwhm not found in heading_bump.ipynb")


def test_fwhm_wraps_across_the_antipode_on_asymmetric_bump():
    # Peak at wedge 4 (3.0), minimum at the antipode wedge 0 (0.0), half-max 1.5.
    # Left crosses between wedges 3 (0.0) and 4 (3.0) at 3.5; right stays above
    # 1.5 through wedge 7 (2.0) and crosses between wedge 7 (2.0) and wedge 0 (0.0)
    # at 7.25 -> width 3.75 wedges (or 11/3 = 3.6667 when wedge 7 is 1.8).
    # Stopping the right scan at wedge 7 misses the wrap to wedge 0 and returns 8.0.
    fwhm = notebook_fwhm()
    profile = np.array([0.0, 0.0, 0.0, 0.0, 3.0, 2.0, 2.0, 1.8])
    assert np.isclose(fwhm(profile), (7 + (1.8 - 1.5) / 1.8) - 3.5, rtol=0, atol=1e-12)
    mirror = profile[[0, 7, 6, 5, 4, 3, 2, 1]]
    assert np.isclose(fwhm(profile), fwhm(mirror), rtol=0, atol=1e-12)
