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

ns = _extract("flybook/worker/merch.py", ["sale_rows"], {"SHARE": 0.4})
ours = {"o1": {"design_id": 1, "margin": 12.0, "owner": "u1"}}

def _order(qty, price, cost):
    return {"id": "ord1", "status": "CONFIRMED", "createdAt": "2026-09-18T00:00:00Z",
            "offers": [{"id": "o1", "variant": {"id": "v1", "quantity": qty,
                        "unitPrice": {"value": price}, "unitCost": {"value": cost}}}]}

def test_impossible_lines_earn_nothing_extra():
    assert ns["sale_rows"](_order(-2, 20.0, 8.0), ours) == []
    assert ns["sale_rows"](_order(1, -20.0, 8.0), ours) == []
    row = ns["sale_rows"](_order(1, 20.0, -8.0), ours)[0]
    assert row["profit"] == 12.0   # the margin, not price - (negative cost)
    assert ns["sale_rows"](_order(2, 20.0, 8.0), ours)[0]["profit"] == 24.0
