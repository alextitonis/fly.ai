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
from types import SimpleNamespace as NS
import control as m
c=m.Controller.__new__(m.Controller); c.mass=0.03; c.gear=np.ones((4,6)); c.lo=np.full(4,-10.0); c.hi=np.full(4,10.0)
c.reset(1.0)
data=NS(xpos=np.zeros((1,3)),cvel=np.zeros((1,6)),xquat=np.array([[1.0,0,0,0]]),qvel=np.zeros(6))
assert np.all(np.isfinite(c(data,0,0.5,0.0,0.0,0.02)))
bad(lambda:c.reset(0),lambda:c.reset(-1),lambda:c.reset(float("nan")),lambda:c.reset(True),lambda:c.reset("1"),
 lambda:c(data,True,0,0,0,0.02),lambda:c(data,0.0,0,0,0,0.02),lambda:c(data,-1,0,0,0,0.02),
 lambda:c(data,0,float("nan"),0,0,0.02),lambda:c(data,0,0,float("inf"),0,0.02),
 lambda:c(data,0,0,0,"x",0.02),lambda:c(data,0,0,0,0,0),lambda:c(data,0,0,0,0,float("nan")),
 lambda:c(data,0,0,0,0,0.02,left=float("nan")))
print("ok")
