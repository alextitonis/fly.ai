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
stub("flybrain",FlyBrain=object)
import probe as m
brain=NS(cell_type=np.array(["DLMn a, b","DNa02","MNad1"]),superclass=np.array(["motor"]*3),
 side=np.array(["L","R","L"]),positions=np.array([[0,0,80000.0],[0,0,80000.0],[0,0,80000.0]]),
 cells=lambda types,side=None:np.array([0]))
g=m.groups(brain); assert "wing power L" in g
assert list(m.cells(brain,["DNa02"],"R"))==[0]; assert list(m.cells(brain,"SNta*","L"))==[]
bad(lambda:m.groups(NS(cell_type=np.array(["A","B"]),superclass=np.array(["motor"]),
   side=np.array(["L","R"]),positions=np.zeros((2,3)))),
 lambda:m.groups(NS(cell_type=np.array([]),superclass=np.array([]),side=np.array([]),positions=np.zeros((0,3)))),
 lambda:m.groups(NS(cell_type=np.array(["A"]),superclass=np.array(["motor"]),side=np.array(["L"]),
   positions=np.array([[0,0,float("nan")]]))),
 lambda:m.groups(object()),
 lambda:m.cells(brain,[],"L"),lambda:m.cells(brain,"","L"),lambda:m.cells(brain,[1],"L"),
 lambda:m.cells(brain,["DNa02"],"X"),lambda:m.cells(brain,["DNa02"],True))
print("ok")
