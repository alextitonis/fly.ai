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


def test_final_checker_quotes_current_markdown():
    # The markdown was corrected to "eigenvalues" and to the 69-of-78
    # floor sentence, but the checker still required the old wording,
    # so the last cell could not pass as committed.
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    md = " ".join(" ".join("".join(c["source"]).split()) for c in nb["cells"] if c["cell_type"] == "markdown")
    code = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert "eigenvalues (0.0467 and 0.0398) both have one" in md
    assert 'has(f"eigenvalues (' in code
    assert "69 of the 78 Holm-significant p-values" in md
    assert "the other nine run from" in code
    assert "because that is the floor" not in code
