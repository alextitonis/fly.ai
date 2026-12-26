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
stub("flybrain",FlyBrain=object)
stub("flybrain.reservoir",Trace=object,fit_ridge=lambda *a:None,run=lambda *a,**k:np.zeros((2,3)))
stub("flybrain.sleep",RidgeHeads=object,Sleeper=object,r2=lambda *a:0.0)
import sleep_example as m
class FakeTrace:
    def __init__(self,brain,idx,tau): pass
    def reset(self): pass
m.Trace=FakeTrace; m.run=lambda brain,steps,encode,trace:np.ones((2,3))
m.ODORS=["ORN_A","ORN_B"]; m.LEVELS=[0.5]
class Brain:
    cell_type=np.array(["PN1","WEDPN1","KC1"])
    def cells(self,names): return np.array([0])
    def reset(self): pass
bank,pn=m.smell_bank(Brain()); assert len(bank)==1 and len(pn)==1
class NoPN(Brain): cell_type=np.array(["KC1","MBON1"])
bad(lambda:m.smell_bank(NoPN()),lambda:m.smell_bank(object()))
print("ok")
