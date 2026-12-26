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

import numpy as np
import control as m
assert m.euler([1,0,0,0])==(0.0,0.0,0.0)
assert m.euler([2,0,0,0])==(0.0,0.0,0.0)
r,p,y=m.euler([np.cos(0.25),np.sin(0.25),0,0]); assert abs(r-0.5)<1e-9 and abs(p)<1e-9
bad(lambda:m.euler([0,0,0,0]),lambda:m.euler([float("nan"),0,0,0]),
 lambda:m.euler([float("inf"),0,0,0]),lambda:m.euler(np.array([True,False,False,False])),
 lambda:m.euler(["1",0,0,0]),lambda:m.euler([1,0,0]),lambda:m.euler([1,0,0,0,0]),
 lambda:m.euler([[1,0,0,0]]),lambda:m.euler(None),lambda:m.euler("1000"),lambda:m.euler(1))
print("ok")
