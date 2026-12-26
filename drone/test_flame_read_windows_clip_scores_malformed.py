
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
class Cap:
    def __init__(s, p): s.n = 0
    def get(s, k): return 25 if k == 1 else 200
    def set(s, k, v): s.n = int(v)
    def read(s):
        s.n += 1
        return (True, np.zeros((96, 128, 3), np.uint8)) if s.n <= 200 else (False, None)
    def release(s): pass
stub("cv2", VideoCapture=Cap, CAP_PROP_FPS=1, CAP_PROP_FRAME_COUNT=2, CAP_PROP_POS_FRAMES=3,
     resize=lambda f, size, interpolation=None: f, cvtColor=lambda f, c: f[:, :, 0] if c == 9 else f,
     COLOR_BGR2RGB=4, COLOR_RGB2GRAY=9, INTER_AREA=3)
m = load("flame", "flame.py")
with tempfile.TemporaryDirectory() as td:
    clip = Path(td) / "clip.mp4"; clip.write_bytes(b"x")
    wins = m.read_windows(clip); assert len(wins) == 4 and len(wins[0]) >= 10
    bad(lambda: m.read_windows(None), lambda: m.read_windows(""), lambda: m.read_windows(123),
        lambda: m.read_windows(Path(td) / "missing.mp4"), lambda: m.read_windows(Path(td)),
        lambda: m.clip_scores(None), lambda: m.clip_scores(Path(td) / "missing.mp4"))
print("ok")
