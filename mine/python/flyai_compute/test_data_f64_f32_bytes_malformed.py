import sys,types
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def load_pkg(modname,filename,pkg="pkg"):
    import importlib.util
    parts=pkg.split(".")
    for i in range(len(parts)):
        q=".".join(parts[:i+1])
        if q not in sys.modules:
            p=types.ModuleType(q); p.__path__=[]; sys.modules[q]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m

import struct
import data as m
assert struct.unpack("<2d",m.f64_bytes([1.5,-2]))==(1.5,-2.0)
assert struct.unpack("<1f",m.f32_bytes([1.5]))==(1.5,)
bad(lambda:m.f64_bytes([float("nan")]),lambda:m.f64_bytes([float("inf")]),lambda:m.f64_bytes([True]),
 lambda:m.f64_bytes(["1.5"]),lambda:m.f64_bytes("ab"),
 lambda:m.f32_bytes([float("nan")]),lambda:m.f32_bytes([float("-inf")]),lambda:m.f32_bytes([False]),
 lambda:m.f32_bytes([1e300]),lambda:m.f32_bytes([None]))
print("ok")
