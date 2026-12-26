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
from pathlib import Path
stub("jepa",CAMS=("a",),DATA=Path("/tmp"),SAMPLE_S=1.0)
import jepa_fit as m

d=m.Data.__new__(m.Data)
d.lab={"seed":np.array([1,2,3,10])}; d.held=np.array([False,False,False,True]); d.windows=np.arange(4); d.n=4
d.frames=np.zeros((4,2),np.uint8)
w,keep=d.train_windows(1.0); assert len(keep)==3
bad(lambda:d.train_windows(0),lambda:d.train_windows(1.5),lambda:d.train_windows(float("nan")),lambda:d.train_windows(True),
 lambda:d.to_gpu(None,"cpu",chunk=0),lambda:d.to_gpu(None,"cpu",chunk=-1),lambda:d.to_gpu(None,"cpu",chunk=True),lambda:d.to_gpu(None,"cpu",chunk=2.5))
print("ok")
