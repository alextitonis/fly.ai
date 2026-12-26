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
m=load_pkg("patrol","patrol.py")
r=m.Lawnmower(0,0,10,10,5,loop=False,step=5)
assert r.goal() is not None and r.progress==0
r.advance(r.goal().copy(),1.0); assert r.i==1
assert r.remaining_length(np.array([0.,0]))>0
bad(lambda:r.advance(np.array([float("nan"),0]),1),lambda:r.advance(np.array([0.,0]),float("nan")),
 lambda:r.advance(np.array([0.,0]),-1),lambda:r.advance(np.array([0.,0]),0),
 lambda:r.advance(np.array([0.,0]),True),lambda:r.advance([0],1),lambda:r.advance("here",1),
 lambda:r.remaining_length(np.array([float("inf"),0])),lambda:r.remaining_length([0,0,0]),
 lambda:r.remaining_length(None))
r.points=[]; r.i=0
bad(lambda:r.progress)
print("ok")
