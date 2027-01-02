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

import subprocess
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
def _no_ffmpeg(*a, **k):
    raise AssertionError("ffmpeg must not start for an impossible config")
ns = _extract("drone/autonomy/blink_eval.py", ["frames"],
              {"np": np, "subprocess": SimpleNamespace(Popen=_no_ffmpeg, PIPE=subprocess.PIPE), "Path": Path})

def test_impossible_frames_config_is_refused():
    for args in ((0, 48, 25.0, None), (64, 0, 25.0, None), (64, 48, 0.0, None),
                 (64, 48, float("nan"), None), (64, 48, 25.0, 0.0), (64, 48, 25.0, -1.0)):
        with pytest.raises(ValueError):
            list(ns["frames"](Path("nope.mp4"), *args))
