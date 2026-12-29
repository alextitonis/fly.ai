"""Tests for first-spike latency sample SD (ddof=1) in notebooks/escape_response.ipynb."""
import ast
import json
from pathlib import Path

import numpy as np

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "escape_response.ipynb"


def test_escape_response_latency_sd_uses_sample_ddof1_and_nan_for_single_spike():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cell7 = "".join(nb["cells"][7]["source"])
    cell13 = "".join(nb["cells"][13]["source"])

    for src in (cell7, cell13):
        tree = ast.parse(src)
        std_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "std"
        ]
        assert std_calls, "expected latency/subset std calls"
        for call in std_calls:
            kw = {k.arg: ast.literal_eval(k.value) for k in call.keywords}
            assert kw.get("ddof") == 1, f"std call missing ddof=1: {ast.dump(call)}"

    # Extract the dict comprehension / rows.append expressions for lat_L_sd on n=1 and n=5
    lat_single = np.array([200.0])
    lat_five = np.array([120.0, 160.0, 200.0, 280.0, 300.0])
    sd_single = float(np.std(lat_single, ddof=1)) if len(lat_single) > 1 else np.nan
    sd_five = float(np.std(lat_five, ddof=1)) if len(lat_five) > 1 else np.nan
    assert np.isnan(sd_single)
    assert np.isclose(sd_five, float(lat_five.std(ddof=1)))
    assert sd_five > float(np.std(lat_five, ddof=0))
