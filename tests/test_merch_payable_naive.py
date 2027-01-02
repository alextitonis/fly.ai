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

import datetime as dt
ns = _extract("flybook/worker/merch.py", ["payable"], {"dt": dt, "PAYABLE_AFTER_DAYS": 30})

def test_naive_ordered_at_is_utc_not_a_crash():
    assert ns["payable"]({"status": "CONFIRMED", "ordered_at": "2020-01-01T00:00:00"}) is True
    assert ns["payable"]({"status": "CONFIRMED", "ordered_at": "2999-01-01T00:00:00"}) is False
    assert ns["payable"]({"status": "SHIPPED", "ordered_at": "2999-01-01T00:00:00"}) is True
