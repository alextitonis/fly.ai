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
import bench_flybrain as m
brain=NS(device="cpu",batch=1,step=lambda inject=():[[1,2]])
ms,spikes=m.time_steps(brain,3,1); assert ms>=0 and spikes==2
bad(lambda:m.time_steps(brain,0,0),lambda:m.time_steps(brain,True,0),lambda:m.time_steps(brain,3,-1),lambda:m.time_steps(brain,2.5,0),
 lambda:m.bench("tpu",10,1,[1]),lambda:m.bench("cpu",0,1,[1]),lambda:m.bench("cpu",10,1,[]),lambda:m.bench("cpu",10,1,[0]),
 lambda:m.bench("cpu",10,1,[1],deterministic="yes"))
print("ok")
