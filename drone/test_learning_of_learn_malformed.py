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
import learning as m
m.reset(); s=m.of(0,4); s["elig"]=np.ones(4,np.float32); m.learn([0],[1.0],4); assert np.all(s["w"]>0)
bad(lambda:m.of(True,4),lambda:m.of(0.0,4),lambda:m.of(-1,4),lambda:m.of(0,0),lambda:m.of(0,True),
 lambda:m.learn([0,1],[1.0],4),lambda:m.learn([0],[1.0,2.0],4),lambda:m.learn([0],[float("nan")],4),
 lambda:m.learn([0],[float("inf")],4),lambda:m.learn([True],[1.0],4),lambda:m.learn([0],[True],4),
 lambda:m.learn([],[],0))
assert np.all(np.isfinite(s["w"]))
print("ok")
