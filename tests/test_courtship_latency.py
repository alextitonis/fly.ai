"""Latency convention in notebooks/courtship.ipynb.

First-spike step indices are 0-based and the stimulus is injected during
that step, so a spike in the first step is one step (20 ms) after onset --
the convention escape_response.ipynb and looming_escape.ipynb already use
("the shortest possible latency is one step"). Courtship reported the raw
index, understating every latency by one step (70 ms instead of 90 ms).
"""
import json
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "courtship.ipynb"


def test_latency_counts_the_step_the_spike_fires_in():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    src = "\n".join("".join(c["source"]) for c in nb["cells"])
    assert "np.median(fired + 1) * brain.dt * 1000" in src
    assert "median first-spike latency 90 ms" in src
