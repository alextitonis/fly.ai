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
import pytest
ns = _extract("radio/channels.py", ["Member", "Show"],
              {"math": math, "CONTEXTS": {"baseline": [], "mate": []}})
Member, Show = ns["Member"], ns["Show"]

def test_impossible_lineup_numbers_are_refused():
    assert Member("fly", "A", "baseline", pitch=1.1, tone=0.5)
    for kw in [dict(pitch=0.0), dict(pitch=float("nan")), dict(tone=1.5), dict(tone=-0.1)]:
        with pytest.raises(ValueError):
            Member("fly", "A", "baseline", **kw)
    cast = [Member("presenter", "A", "baseline"), Member("expert", "B", "mate")]
    assert Show("s", "S", "t", cast, turn_seconds=(2.5, 4.0))
    for kw in [dict(turn_seconds=(0.0, 4.0)), dict(turn_seconds=(2.5, float("inf"))), dict(noise=-0.1)]:
        with pytest.raises(ValueError):
            Show("s", "S", "t", cast, **kw)
    with pytest.raises(ValueError):
        Show("s", "S", "t", [])
