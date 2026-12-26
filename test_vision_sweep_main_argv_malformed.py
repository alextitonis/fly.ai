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
calls=[]
brain=NS(cell_type=np.array(["R1-6","L1","LC4","LPLC2","DNp01","DNa02","MDN","DNg100"]*2))
stub("flybrain",FlyBrain=lambda:(calls.append(1),brain)[1])
stub("flybrain.eyes",Eyes=object,blob_for=lambda *a:None)
import sweep as m
m.sides=lambda brain:np.array(["L"]*8+["R"]*8)
m.run=lambda brain,sc,groups:({k:1.0 for k in groups},2.0)
sys.argv=["sweep.py","1"]; m.main(); assert calls==[1]
for argv in (["x","0"],["x","-1"],["x","14"],["x","1.5"],["x","x"],["x","1","2"]):
    sys.argv=argv; bad(lambda:m.main())
assert calls==[1]
print("ok")
