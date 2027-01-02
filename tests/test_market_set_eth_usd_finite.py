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
ns = _extract("flybook/worker/market.py", ["set_eth_usd"], {"math": math, "_eth_usd": [2500.0]})

def test_impossible_eth_price_is_ignored():
    for bad in (float("inf"), float("nan"), -1.0, None):
        ns["set_eth_usd"](bad)
        assert ns["_eth_usd"][0] == 2500.0
    ns["set_eth_usd"](3000.123)
    assert ns["_eth_usd"][0] == 3000.12
