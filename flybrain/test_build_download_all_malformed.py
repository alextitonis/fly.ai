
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
stub("pyarrow"); stub("pyarrow.feather")
stub("scipy"); stub("scipy.sparse", csr_matrix=object, save_npz=lambda *a, **k: None)
stub("pkg.data", DATA=Path("/tmp"))
m = load("build", "build.py")
with tempfile.TemporaryDirectory() as td:
    raw = Path(td) / "raw"; raw.mkdir()
    for name in m.SOURCES: (raw / name).write_bytes(b"x")
    m.download_all(raw); m.download_all(str(raw))
    f = Path(td) / "file"; f.write_text("x")
    bad(lambda: m.download_all(None), lambda: m.download_all(123), lambda: m.download_all(""),
        lambda: m.download_all(f), lambda: m.build(None), lambda: m.build(""),
        lambda: m.build(True), lambda: m.build(123), lambda: m.build(f))
print("ok")
