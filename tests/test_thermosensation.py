import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _signflip_p():
    nb = json.loads((ROOT / "notebooks" / "thermosensation.ipynb").read_text(encoding="utf-8"))
    src = next(
        "".join(c.get("source", []))
        for c in nb["cells"]
        if "def signflip_p" in "".join(c.get("source", []))
    )
    ns = {"np": np}
    exec(src[: src.index("def _brute")], ns)
    return ns["signflip_p"]


def test_signflip_p_zero_sum_is_one_not_above():
    signflip_p = _signflip_p()
    # A zero observed sum is the least extreme outcome: every sign pattern is
    # at least as extreme, so p = 1 exactly (the two tails overlap fully).
    assert signflip_p(np.array([1.0, -1.0])) == 1.0
    assert signflip_p(np.array([0.125, -0.125] * 12)) == 1.0
    assert signflip_p(np.ones(24)) == 2 / 2**24


def test_thermosensation_tests_csv_p_values_are_probabilities():
    with open(ROOT / "notebooks" / "thermosensation" / "tests.csv") as f:
        rows = list(csv.DictReader(f))
    assert rows
    assert all(0.0 <= float(r["p"]) <= 1.0 for r in rows)
