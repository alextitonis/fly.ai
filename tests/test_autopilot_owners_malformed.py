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

class Flags:
    def __init__(self):
        self.missions = self.duels = self.breed = False
ns = _extract("flybook/worker/autopilot.py", ["owners"], {"Flags": Flags})
W = "0x" + "ab" * 20

def test_malformed_passes_are_skipped_not_fatal():
    passes = [{"owner": W, "settings": ["missions"]},
              {"owner": W, "settings": {"flybook": "missions"}},
              {"owner": "0x" + "z" * 40, "settings": {"missions": True}},
              {"owner": W, "settings": {"missions": True}}]
    got = ns["owners"](passes)
    assert list(got) == [W] and got[W].missions
