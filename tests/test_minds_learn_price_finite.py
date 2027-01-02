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
ns = _extract("flybook/worker/minds.py", ["clip", "tube", "trade_reward", "learn"],
              {"math": math, "CHANNELS": ["target", "threat", "wind"],
               "ACTIONS": ["buy", "panic_sell", "take_profit", "sell"], "HORIZON": 3,
               "FEE_LOG": 0.003, "FEE_LOG_BY": {}, "BIAS_RECOVER": 0.02,
               "GAIN_RANGE": (0.2, 2.5), "BIAS_RANGE": (0.0, 2.0)})

def _mind():
    return {"traits": {"lr": 0.05, "memory_size": 20, "tube_growth": 0.1, "tube_decay": 0.02},
            "learned": {"gains": {c: 1.0 for c in ("target", "threat", "wind")},
                        "bias": {a: 1.0 for a in ("buy", "panic_sell", "take_profit", "sell")},
                        "open": [{"symbol": "BTC", "price": 100.0, "action": "buy", "drive": {},
                                  "state": [0.0] * 4, "round": 0}]},
            "memory": [], "tubes": {},
            "stats": {"rounds": 3, "rewards": 0.0, "good_trades": 0, "bad_trades": 0, "vetoes": 0, "dopamine": 0.0}}

def test_nan_price_leaves_the_trade_open_and_stats_clean():
    mind = _mind()
    assert ns["learn"](mind, {"BTC": float("nan")}, {}, {}) == 0.0
    assert len(mind["learned"]["open"]) == 1
    assert mind["stats"]["rewards"] == 0.0 and mind["memory"] == []
    ns["learn"](mind, {"BTC": 110.0}, {}, {})
    assert mind["learned"]["open"] == [] and mind["stats"]["good_trades"] == 1
