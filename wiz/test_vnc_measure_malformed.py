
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

import numpy as np
stub("flybrain", FlyBrain=object)
def fake_run(brain, extra, steps, watch): return np.zeros((len(watch), 2))
stub("probe", STEPS=10, groups=lambda b: {}, run=fake_run)
m = load("vnc", "vnc.py")
class Brain:
    dt = 0.01
    def reset(s, seed=None): pass
    def cells(s, types, side=None): return np.array([0])
g = {"A L": np.array([0, 1]), "A R": np.array([2])}
out = m.measure(Brain(), g, np.array([1, 3]), 0.01, 7)
assert out["rest"]["vnc_mean"] == 0.0 and "DNg100" in out
bad(lambda: m.measure(Brain(), g, np.array([1]), float("nan"), 7),
    lambda: m.measure(Brain(), g, np.array([1]), 0.0, True),
    lambda: m.measure(Brain(), g, np.array([1]), 0.0, -1),
    lambda: m.measure(Brain(), g, np.array([1]), 0.0, 1.5),
    lambda: m.measure(Brain(), {}, np.array([1]), 0.0, 7),
    lambda: m.measure(Brain(), {"A": np.array([])}, np.array([1]), 0.0, 7),
    lambda: m.measure(Brain(), {"A": np.array([-1])}, np.array([1]), 0.0, 7),
    lambda: m.measure(Brain(), g, np.array([]), 0.0, 7),
    lambda: m.measure(Brain(), g, np.array([1.5]), 0.0, 7),
    lambda: m.measure(Brain(), g, np.array([1]), "x", 7))
b = Brain(); b.dt = float("nan"); bad(lambda: m.measure(b, g, np.array([1]), 0.0, 7))
print("ok")
