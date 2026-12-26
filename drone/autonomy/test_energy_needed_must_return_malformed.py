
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

m = load("energy", "energy.py")
p = m.EnergyPolicy(flight_time=420, cruise=5)
assert 0.10 < p.needed(100, 10, 2) < 0.30
assert p.must_return(0.05, 100) and not p.must_return(0.99, 100)
bad(lambda: p.needed(float("nan")), lambda: p.needed(-1), lambda: p.needed(True),
    lambda: p.needed("100"), lambda: p.needed(0, height=-1), lambda: p.needed(0, sigma=float("inf")),
    lambda: p.must_return(float("nan"), 0), lambda: p.must_return(1.5, 0), lambda: p.must_return(-0.1, 0),
    lambda: p.must_return(True, 0))
p.cruise = 0; bad(lambda: p.needed(10))
print("ok")
