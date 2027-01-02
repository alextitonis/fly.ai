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
import pytest
started = []
class FakeThread:
    def __init__(self, target, args, name, daemon):
        self.name = name
    def start(self):
        started.append(self.name)
ns = _extract("flybook/worker/jobs.py", ["start"],
              {"threading": SimpleNamespace(Thread=FakeThread), "guarded": lambda n, fn: None,
               "LOOPS": {"keeper": object(), "merch": object()}})

def test_unknown_loop_starts_nothing_and_duplicates_run_once():
    with pytest.raises(ValueError):
        ns["start"](["keeper", "bogus"])
    assert started == []
    ns["start"](["keeper", "keeper", "merch"])
    assert started == ["keeper", "merch"]
