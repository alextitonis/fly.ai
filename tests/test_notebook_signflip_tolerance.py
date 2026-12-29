"""Verify notebook sign-flip helpers use scale-relative tie tolerances matching flybrain.stats.sign_flip."""
import ast
import json
from pathlib import Path

import numpy as np

from flybrain.stats import sign_flip

ROOT = Path(__file__).resolve().parents[1]


def _lift_fn(nb_name: str, cell_idx: int, fn_name: str, extra_ns: dict | None = None):
    nb = json.loads((ROOT / "notebooks" / nb_name).read_text(encoding="utf-8"))
    tree = ast.parse("".join(nb["cells"][cell_idx]["source"]))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn_name)
    ns = {"np": np, **(extra_ns or {})}
    exec(compile(ast.Module([node], []), nb_name, "exec"), ns)
    return ns[fn_name]


def test_small_and_large_scale_deltas_match_flybrain_sign_flip():
    flies = 16
    signs_16 = 1 - 2 * ((np.arange(2 ** flies)[:, None] >> np.arange(flies)) & 1)
    fns = [
        _lift_fn("looming_escape.ipynb", 8, "exact_paired_test"),
        _lift_fn("resting_regimes.ipynb", 11, "signflip_p", {"SIGNS": signs_16}),
        _lift_fn("t4t5_direction.ipynb", 17, "signflip_p"),
    ]
    # Small consistent positive differences (previously <= 1e-12 / 1e-9 collapsed obs - const <= 0 -> p = 1.0)
    for scale in (1e-14, 5e-13, 5e-11, 1.0, 1e5):
        d = np.full(16, scale, dtype=float)
        expected = sign_flip(d).p
        assert expected == 2.0 / (2 ** 16)
        for fn in fns:
            assert fn(d) == expected

    # Mixed differences with floating-point summation ties at large magnitude
    d_mixed = np.array([1.0, 2.0, -3.0, 4.0, -1.5, 0.5, 2.25, -2.25,
                        1.1, -0.6, 0.4, -0.9, 3.2, -1.2, 0.8, -0.8]) * 1e5
    expected_mixed = sign_flip(d_mixed).p
    for fn in fns:
        assert np.isclose(fn(d_mixed), expected_mixed, rtol=0, atol=1e-12)
