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

import re
ns = _extract("flybook/worker/api.py", ["wallet_of"],
              {"WALLET": re.compile(r"0x[0-9a-fA-F]{40}")})
wallet_of = ns["wallet_of"]
good = "0x" + "ab" * 20

def _user(address):
    return {"identities": [{"provider": "web3", "identity_data": {"custom_claims": {"address": address}}}]}

def test_longer_hex_is_not_a_wallet():
    assert wallet_of(_user(good + "f")) is None
    assert wallet_of(_user(good)) == good
    sub = {"identities": [{"provider": "web3", "identity_data": {"sub": f"web3:ethereum:{good}"}}]}
    assert wallet_of(sub) == good
