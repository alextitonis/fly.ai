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
ns = _extract("flybook/worker/autopilot.py", ["plan"],
              {"Plan": lambda **kw: kw, "POKES_DAY": 3, "POKES_MAX": 6, "LIKES_DAY": 5,
               "DUELS_PER_DAY": 3, "BREEDS_PER_DAY": 1})
flags = SimpleNamespace(missions=True, duels=True, breed=True)

def test_negative_counts_never_exceed_the_caps():
    got = ns["plan"](flags, SimpleNamespace(pokes=-2, stirred=0, likes=-10, duels=-1, breeds=-1))
    assert got["likes"] == 5
    done = ns["plan"](flags, SimpleNamespace(pokes=3, stirred=1, likes=5, duels=3, breeds=1))
    assert done == {"poke": False, "likes": 0, "duel": False, "breed": False}
