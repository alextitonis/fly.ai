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
from types import SimpleNamespace
ns = _extract("flybook/worker/market.py", ["real_prices"],
              {"math": math, "vol_of": lambda s, vols=None: 0.01,
               "live_prices": SimpleNamespace(TOKENS=[("BTC", "Bitcoin", "0x0", "major")])})
coins = [{"symbol": "BTC", "price": 100.0}]

def test_glitched_live_price_keeps_the_last_price():
    for bad in (float("nan"), float("inf"), -5.0):
        out, events = ns["real_prices"](coins, {"BTC": bad})
        assert out[0]["price"] == 100.0 and events == []
    out, _ = ns["real_prices"](coins, {"BTC": 101.0})
    assert out[0]["price"] == 101.0
