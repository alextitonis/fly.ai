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
minds = SimpleNamespace(BIAS_BLOCK=0.15, BIAS_RANGE=(0.0, 2.0),
                        situation=lambda drive, share: [0.0] * 4, recall=lambda *a, **k: (None, 0))
ns = _extract("flybook/worker/market.py", ["decide"],
              {"math": math, "minds": minds, "launches": SimpleNamespace(live=lambda c: True),
               "fee_of": lambda s: 0.0, "value": lambda p, prices: p["eth"],
               "MIN_TRADE_ETH": 2.5, "LIFT_TO_MIN": False, "MIN_SELL_ETH": None})

def _decide(bias):
    portfolio = {"eth": 1000.0, "holdings": {}}
    mind = {"learned": {"bias": {"buy": bias}}, "traits": {"risk": 0.2, "caution": 0.01, "k": 3}}
    drive = {"target": {"symbol": "BTC"}, "threat": {"symbol": None}}
    return ns["decide"](portfolio, [{"key": "turned", "z": 5.0}], drive, {"BTC": 10.0}, mind,
                        {"dopamine": True, "memory": False})

def test_nan_bias_buys_at_risk_not_everything():
    trade, action, _ = _decide(float("nan"))
    assert action == "buy" and trade["eth"] == 200.0
    trade, _, _ = _decide(float("inf"))
    assert trade["eth"] == 400.0   # clamped to the top of the bias range
