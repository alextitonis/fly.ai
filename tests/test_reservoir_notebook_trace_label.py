"""The reservoir notebook's Kenyon-cell activity metric is a trace threshold,
not a per-step firing fraction: with tau=100 ms and dt=20 ms a trace above 0.5
is kept there 4 steps by one spike (decay**3 > 0.5 > decay**4; bursts longer).
The printed label and the conclusion must say so, not "active at a given step"
or "spikes every step" (a cell firing once every 4 steps scores 100%).

Run: python -m pytest tests/test_reservoir_notebook_trace_label.py -q
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "notebooks" / "reservoir.ipynb"


def notebook_text():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    parts = []
    for cell in nb["cells"]:
        parts.extend(cell.get("source", []))
        for out in cell.get("outputs", []):
            parts.extend(out.get("text", []))
    return "".join(parts)


def test_trace_threshold_covers_four_steps():
    decay = math.exp(-0.020 / 0.1)  # dt / tau as used in the notebook
    assert decay ** 3 > 0.5 > decay ** 4


def test_activity_metric_is_labelled_as_a_trace_threshold():
    text = notebook_text()
    assert "(act[:, :len(kc)] > 0.5).mean()" in text
    assert "trace > 0.5 (one spike keeps it there 4 steps)" in text
    assert "active at a given step" not in text
    assert "spikes every step" not in text
    assert "spiked within the last 3 steps" not in text
