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

from types import SimpleNamespace
buys = []
launches = SimpleNamespace(live=lambda c: True, buy=lambda c, flow: (buys.append(flow), c.update(price=c["price"] * 1.01)))
ns = _extract("flybook/worker/feedflow.py", ["crowd"],
              {"launches": launches, "LIKE_ETH": 0.003, "COMMENT_ETH": 0.005, "CROWD_CAP": 0.05})
coin = {"creator": "fly1", "symbol": "FLY", "price": 1.0}

def test_impossible_counts_do_not_buy_nan():
    events = ns["crowd"]([dict(coin)], {"fly1": float("nan")}, {"fly1": 2})
    assert buys == [0.01] and events[0]["likes"] == 0
    buys.clear()
    assert ns["crowd"]([dict(coin)], {"fly1": -100}, {"fly1": 2})[0]["likes"] == 0
    assert buys == [0.01]
