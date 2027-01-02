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

import json, math
import numpy as np
import pytest
ns = _extract("flybook/worker/actions.py", ["ActionReader"],
              {"np": np, "json": json, "math": math, "Episodes": object, "clean": lambda s: s,
               "ACTIONS": [{"key": k} for k in ("jumped", "backed_up", "walked", "turned", "groomed", "buzzed")],
               "SD_FLOOR": 1.0, "Z_MIN": 3.0, "MIN_EXTRA": 3.0, "SIDE_MIN": 1.0, "PROFILE_SAMPLES": 12, "TURNED": 3})
Reader = ns["ActionReader"]

def _reader():
    r = object.__new__(Reader); r.own = {}; return r

def test_nonfinite_saved_profile_is_skipped():
    r = _reader()
    bad = {"p": {"mean": [float("nan")] * 8, "sd": [1.0] * 8}, "q": {"mean": [0.0] * 8, "sd": [float("inf")] * 8}}
    assert r.import_profiles(bad) == 0 and r.own == {}
    assert r.import_profiles({"ok": {"mean": [0.0] * 8, "sd": [1.0] * 8}}) == 1

def test_nonfinite_standard_rest_is_refused():
    rest = {k: {"mean": 0.0, "sd": 1.0} for k in ("jumped", "backed_up", "walked", "turned", "groomed", "buzzed")}
    rest["jumped"]["mean"] = float("nan")
    with pytest.raises(ValueError):
        _reader().use(rest)
    with pytest.raises(ValueError):
        _reader().fit_values(np.array([[float("inf")] * 6]))
