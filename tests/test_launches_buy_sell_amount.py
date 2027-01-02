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

import pytest
ns = _extract("flybook/worker/launches.py", ["pool_price", "buy", "sell"], {"FEE": 0.003})

def _coin():
    return {"pool_eth": 1.0, "pool_tokens": 1000.0, "price": 0.001}

def test_impossible_amounts_do_not_move_the_pool():
    for bad in (0.0, -0.1, float("nan"), float("inf")):
        coin = _coin()
        with pytest.raises(ValueError):
            ns["buy"](coin, bad)
        assert coin == _coin()
        with pytest.raises(ValueError):
            ns["sell"](coin, bad)
        assert coin == _coin()
    assert ns["buy"](_coin(), 0.1) > 0
    assert ns["sell"](_coin(), 10.0) > 0
