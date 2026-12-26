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
    if pkg not in sys.modules:
        p=types.ModuleType(pkg); p.__path__=[]; sys.modules[pkg]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m
import numpy as np, video as m
from types import SimpleNamespace as NS
r=m.Recorder.__new__(m.Recorder); r.f_small=None
d=NS(rounded_rectangle=lambda *a,**k:None,text=lambda *a,**k:None)
assert m.font(12) is not None; r._bar(d,0,0,100,0.5,(1,2,3),"x")
bad(lambda:m.font(0),lambda:m.font(-3),lambda:m.font(True),lambda:m.font(12,bold="yes"),
 lambda:r._bar(d,0,0,100,float("nan"),(1,2,3),"x"),lambda:r._bar(d,0,0,100,1.5,(1,2,3),"x"),
 lambda:r._bar(d,0,0,100,-0.1,(1,2,3),"x"),lambda:r._bar(d,0,0,100,True,(1,2,3),"x"))
print("ok")
