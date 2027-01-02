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
from pathlib import Path

class _Brain:
    dt = 0.02

def _run(tmp_path, meta_text):
    meta_path, readout_path = tmp_path / "readout.json", tmp_path / "readout.npz"
    meta_path.write_text(meta_text)
    readout_path.write_bytes(b"not a readout")
    calls = []
    class _Fresh:
        cv_score = 0.5
        def save(self, path):
            pass
    fresh = _Fresh()
    ns = _extract("radio/decode.py", ["fingerprint", "calibrate_cached"],
                  {"json": json, "CALIBRATION_VERSION": 1, "CONTEXTS": {"baseline": []},
                   "META_PATH": meta_path, "READOUT_PATH": readout_path, "MODEL_DIR": tmp_path,
                   "CALIBRATION_TRIALS": 8,
                   "calibrate": lambda brain, trials, seed: calls.append(1) or (fresh, 0.5),
                   "Readout": type("R", (), {"load": staticmethod(lambda p: (_ for _ in ()).throw(ValueError("corrupt")))}),
                   "dt": __import__("datetime")})
    out = ns["calibrate_cached"](_Brain())
    assert out == (fresh, 0.5) and calls == [1]

def test_corrupt_meta_recalibrates(tmp_path):
    _run(tmp_path, "{truncated")

def test_incomplete_meta_recalibrates(tmp_path):
    fp = {"version": 1, "contexts": {"baseline": []}, "dt": 0.02, "trials": 8, "seed": 7}
    _run(tmp_path, json.dumps({"fingerprint": fp}))
