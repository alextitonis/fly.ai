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

import errno, hashlib, ipaddress, json, math, os, random, socket, time, uuid
from collections import deque
from typing import Callable, Sequence
import pytest
class _Link:
    pass
ns = _extract("drone/autonomy/udp_link.py", ["UdpLink"],
              {"Link": _Link, "errno": errno, "hashlib": hashlib, "ipaddress": ipaddress, "json": json,
               "math": math, "os": os, "random": random, "socket": socket, "time": time, "uuid": uuid,
               "deque": deque, "Callable": Callable, "Sequence": Sequence, "PROTOCOL_VERSION": 1, "DEFAULT_GROUP": "239.255.77.1", "DEFAULT_PORT": 47771,
               "DEFAULT_MAX_BYTES": 1400, "DEFAULT_MAX_AGE": 5.0, "_WSAEMSGSIZE": 10040,
               "_WSAECONNRESET": 10054, "_EMSGSIZE": -1})

def test_impossible_age_and_down_are_refused():
    for kw in ({"max_age": float("nan")}, {"max_age": -1.0}, {"down": (10.0, 5.0)}, {"down": (0.0, float("inf"))}):
        with pytest.raises(ValueError):
            ns["UdpLink"]("127.0.0.1", 0, **kw)
    link = ns["UdpLink"]("127.0.0.1", 0, max_age=None, down=(0.0, 1.0))
    link.close()
