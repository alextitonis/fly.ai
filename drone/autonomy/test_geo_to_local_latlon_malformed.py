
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

m = load("geo", "geo.py")
h = m.HomeFrame(51.5, -0.12, 30)
x, y, z = h.to_local(51.501, -0.119, 40); assert y > 100 and x > 50 and z == 10
lat, lon, alt = h.to_latlon(x, y, z); assert abs(lat - 51.501) < 1e-9 and abs(lon + 0.119) < 1e-9 and alt == 40
bad(lambda: h.to_local(float("nan"), 0), lambda: h.to_local(91, 0), lambda: h.to_local(0, 181),
    lambda: h.to_local(True, 0), lambda: h.to_local(0, "0"), lambda: h.to_local(0, 0, float("inf")),
    lambda: h.to_latlon(float("nan"), 0), lambda: h.to_latlon(0, 10**9), lambda: h.to_latlon(True, 0),
    lambda: h.to_latlon(0, 0, "1"), lambda: m.HomeFrame(90, 0).to_latlon(100, 0))
print("ok")
