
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

from pathlib import Path
import numpy as np
class Fake:
    def fit(s, X, y): s.classes_ = np.unique(y); return s
    def predict_proba(s, X):
        p = np.full((len(X), 4), 0.03); p[np.arange(len(X)), np.argmax(X[:, :4], 1)] = 0.91; return p
    def predict(s, X): return np.argmax(X[:, :4], 1)
stub("sklearn"); stub("sklearn.linear_model", LogisticRegression=lambda **k: object())
stub("sklearn.pipeline", make_pipeline=lambda *a: Fake())
stub("sklearn.preprocessing", StandardScaler=lambda: object())
stub("gestures", FRAMES=4, GESTURES=["a", "b", "push", "pull"], OUT=Path("/tmp"),
     dn_features=lambda c: np.asarray(c, float).reshape(len(c), -1)[:, :4] if False else np.asarray(c, float)[:, 0, :])
m = load("readout_checks", "readout_checks.py")
def data(labels):
    labels = np.array(labels); c = np.zeros((len(labels), 4, 4)); c[np.arange(len(labels)), :, labels] = 1
    return c, labels
tr, ty = data([0, 1, 2, 3] * 4); te, ey = data([0, 1, 2, 3] * 2)
assert m.think_less(tr, ty, te, ey)["accuracy"] == 1.0
assert m.refuse(tr, ty, te, ey)["refused_unseen"] in (0.0, 1.0)
nan_tr = tr.copy(); nan_tr[0, 0, 0] = float("nan")
bad(lambda: m.think_less(nan_tr, ty, te, ey), lambda: m.think_less(tr, ty[:-1], te, ey),
    lambda: m.think_less(tr, ty, te[:1], ey[:1]), lambda: m.think_less(tr, ty.astype(float), te, ey),
    lambda: m.refuse(tr, ty, te, np.zeros_like(ey)), lambda: m.refuse(tr, ty, te, ey - 1),
    lambda: m.notice_change(tr, ty, batch=0), lambda: m.notice_change(tr, ty, batch=True),
    lambda: m.notice_change(nan_tr, ty))
print("ok")
