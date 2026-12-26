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
state={"cells":np.array([0,1]),"activity":np.ones((25,4))}; fits=[]
class Brain:
    def cells(self,types,side=None): return state["cells"]
class Trace:
    def __init__(self,*a,**k): pass
    def reset(self): pass
class Readout:
    @classmethod
    def fit(cls,X,y,kind=None,verbose=False):
        fits.append(kind); r=cls(); r.predict=lambda X:np.full(len(X),0.9); return r
stub("flybrain",FlyBrain=lambda **kw:Brain())
stub("flybrain.reservoir",Readout=Readout,Trace=Trace,run=lambda brain,steps,encode=None,trace=None:state["activity"])
import flyreservoir_example as m
m.main(); assert fits==["logistic","ridge"]
for cells,act in ((np.array([],dtype=int),np.ones((25,4))),(np.array([-1]),np.ones((25,4))),
                  (np.array([0.5]),np.ones((25,4))),(np.array([0,1]),np.full((25,4),float("nan"))),
                  (np.array([0,1]),np.full((25,4),float("inf"))),(np.array([0,1]),np.ones(25))):
    state["cells"],state["activity"]=cells,act; fits.clear(); bad(lambda:m.main()); assert not fits
print("ok")
