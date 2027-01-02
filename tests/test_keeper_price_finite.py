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
FLYAI = "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C"
def _get(url, timeout=0):
    if "dexscreener" in url:
        return SimpleNamespace(json=lambda: [{"baseToken": {"address": FLYAI}, "priceUsd": "inf",
                                              "liquidity": {"usd": 1000}}])
    return SimpleNamespace(json=lambda: {"data": {"attributes": {"price_usd": "inf"}}})
ns = _extract("flybook/worker/flyai_keeper.py", ["dexscreener", "gecko"],
              {"math": math, "FLYAI": FLYAI, "requests": SimpleNamespace(get=_get)})

def test_infinite_price_is_no_price():
    assert ns["dexscreener"]() is None
    assert ns["gecko"]() is None
