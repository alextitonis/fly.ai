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

import json
from types import SimpleNamespace
import pytest
class MemeError(Exception):
    def __init__(self, status, message):
        super().__init__(message); self.status = status
def _reply(content):
    return SimpleNamespace(json=lambda: {"choices": [{"message": {"content": content}}]})
for content, ok in (("[]", False), ('"yes"', False), ('{"allow": true}', True)):
    ns = _extract("flybook/worker/memes.py", ["check_idea"],
                  {"json": json, "MemeError": MemeError, "OPENROUTER": "https://x", "CHECK_MODEL": "m",
                   "CHECK_SYSTEM": "s", "_headers": lambda: {},
                   "requests": SimpleNamespace(post=lambda *a, **k: _reply(content))})
    if ok:
        ns["check_idea"]("a fly with a hat")
    else:
        with pytest.raises(MemeError):
            ns["check_idea"]("a fly with a hat")
