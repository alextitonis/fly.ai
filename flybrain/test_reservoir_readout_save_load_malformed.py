
import sys, types, os, importlib.util
def stub(name, **kw):
    m = types.ModuleType(name)
    for k, v in kw.items(): setattr(m, k, v)
    sys.modules[name] = m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def load(modname, filename, pkg="pkg"):
    parts = pkg.split(".")
    for i in range(len(parts)):
        q = ".".join(parts[:i+1])
        if q not in sys.modules:
            p = types.ModuleType(q); p.__path__ = []; sys.modules[q] = p
    spec = importlib.util.spec_from_file_location(f"{pkg}.{modname}", os.path.join(os.path.dirname(os.path.abspath(__file__)), filename))
    m = importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"] = m
    spec.loader.exec_module(m); return m

import tempfile
from pathlib import Path
import numpy as np
stub("scipy"); stub("scipy.optimize", minimize=lambda *a, **k: None)
stub("scipy.special", expit=lambda x: 1 / (1 + np.exp(-x)))
stub("scipy.stats", rankdata=lambda x: x)
m = load("reservoir", "reservoir.py")
basis = (np.zeros(3), np.eye(3, 2), np.ones(2))
r = m.Readout("ridge", basis, np.array([1.0, 2.0]), 0.5, 0.9, 2, 0.1)
with tempfile.TemporaryDirectory() as td:
    p = Path(td) / "model.npz"; r.save(p)
    back = m.Readout.load(p); assert back.kind == "ridge" and back.components == 2
    bad(lambda: r.save(None), lambda: r.save(""), lambda: r.save(Path(td)),
        lambda: m.Readout.load(None), lambda: m.Readout.load(""), lambda: m.Readout.load(123),
        lambda: m.Readout.load(Path(td) / "missing.npz"))
    r.w = np.array([float("nan"), 1.0]); bad(lambda: r.save(Path(td) / "x.npz"))
    r.w = np.array([1.0, 2.0]); r.kind = "bogus"; bad(lambda: r.save(Path(td) / "x.npz"))
    np.savez(Path(td) / "bad.npz", kind="ridge", mu=np.zeros(3), P=np.eye(3, 2), sd=np.ones(2),
             w=np.array([float("inf"), 1.0]), b=0.0, cv_score=0.5, components=2, lam=0.1)
    bad(lambda: m.Readout.load(Path(td) / "bad.npz"))
    np.savez(Path(td) / "empty.npz", x=1)
    bad(lambda: m.Readout.load(Path(td) / "empty.npz"))
print("ok")
