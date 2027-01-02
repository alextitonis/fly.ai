import ast
from pathlib import Path

def _extract(rel, names, ns):
    tree = ast.parse((Path(__file__).resolve().parent.parent / rel).read_text())
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names), names
    for n in nodes:
        n.decorator_list = []
    exec(compile(ast.Module(body=nodes, type_ignores=[]), rel, "exec"), ns)
    return ns

import math
import numpy as np
ns = _extract("flybook/worker/market.py", ["fly_vols", "zscores"],
              {"math": math, "np": np, "KIND": {}, "vol_of": lambda s, vols=None: 0.01,
               "VOL_WINDOW": 24, "VOL_MIN_N": 6})

def test_impossible_history_price_is_ignored():
    got = ns["zscores"]({"BTC": 110.0}, [{"BTC": -100.0}])
    assert got == {"move": {}, "chop": 0.0}
    assert ns["fly_vols"]([{"FLY": float("inf")}] * 8) == {}
    got = ns["zscores"]({"BTC": 110.0}, [{"BTC": 100.0}])
    assert got["move"]["BTC"] > 0
