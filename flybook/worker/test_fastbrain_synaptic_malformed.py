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
import numpy as np
stub("numba",njit=lambda *a,**k:(lambda f:f))
stub("flybrain",FlyBrain=object)
import fastbrain as m
b=m.FastBrain.__new__(m.FastBrain)
b.device="cpu"; b.n=2; b.batch=2; b._current=None
b.indptr=np.array([0,1,1]); b.indices=np.array([1]); b.weights=np.array([0.5],np.float32)
assert b.synaptic_input(np.array([0]))[1,0]==0.5
bad(lambda:b.synaptic_input(np.array([-1])),lambda:b.synaptic_input(np.array([4])),
 lambda:b.synaptic_input(np.array([0.5])),lambda:b.synaptic_input(np.array([[0]])),
 lambda:b.synaptic_input(np.array([True])))
print("ok")
