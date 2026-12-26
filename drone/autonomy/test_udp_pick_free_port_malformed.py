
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

stub("pkg.core", Link=object)
m = load("udp_link", "udp_link.py")
assert isinstance(m.pick_free_udp_port(), int) and m.pick_free_udp_port() > 0
assert m.pick_free_udp_port("localhost") > 0
bad(lambda: m.pick_free_udp_port(None), lambda: m.pick_free_udp_port(123),
    lambda: m.pick_free_udp_port(""), lambda: m.pick_free_udp_port(" 127.0.0.1"),
    lambda: m.pick_free_udp_port("256.0.0.1"), lambda: m.pick_free_udp_port("::1"),
    lambda: m.pick_free_udp_port("not a host"))
print("ok")
