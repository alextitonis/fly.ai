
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
class Pose:
    def __init__(s, t=0.0, x=0.0, y=0.0, z=10.0, heading=0.0): s.t, s.x, s.y, s.z, s.heading = t, x, y, z, heading
class Cam:
    hfov, pitch = 1.0, 0.5
class Det:
    def __init__(s, *a): s.a = a
stub("pkg.core", Camera=Cam, Detection=Det, Pose=Pose)
class Eye:
    score_val = 0.9
    def score(s, frames): return [Eye.score_val]
stub("smoke", SmokeEye=Eye, CUTOFF=0.5)
m = load("detect", "detect.py")
d = m.SmokeDetector(looks=2, every=1)
f = np.zeros((8, 8, 3), np.uint8)
assert d.detect(f, Pose(0), Cam()) == []
out = d.detect(f, Pose(1), Cam()); assert len(out) == 1 and out[0].a[0] == "fire"
assert d.detect(None, Pose(2), Cam()) == []
bad(lambda: m.SmokeDetector(looks=0), lambda: m.SmokeDetector(looks=True),
    lambda: m.SmokeDetector(cutoff=float("nan")), lambda: m.SmokeDetector(cutoff=2),
    lambda: m.SmokeDetector(every=0), lambda: m.SmokeDetector(max_gap=-1),
    lambda: m.SmokeDetector(max_gap=float("inf")),
    lambda: d.detect(f, Pose(float("nan")), Cam()), lambda: d.detect("frame", Pose(3), Cam()),
    lambda: d.detect(np.zeros((0, 3)), Pose(3), Cam()))
Eye.score_val = float("nan"); bad(lambda: d.detect(f, Pose(4), Cam()))
print("ok")
