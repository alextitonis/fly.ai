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
from types import SimpleNamespace as NS
stub("flybrain",FlyBrain=object)
stub("probe",groups=lambda *a:{},run=lambda brain,inj,steps,watch:np.ones((len(watch),3)))
stub("vnc",COMMANDS={},DN_VOLTS=1.0,motor_keys=lambda *a:[],verdict=lambda *a:None)
import vnc3 as m
brain=NS(dt=0.02,reset=lambda seed=None:None)
out=m.measure(brain,{"a":np.array([0])},np.array([1]),3)
assert out["rest"]["vnc_mean"]==1.0
bad(lambda:m.measure(NS(dt=float("nan"),reset=lambda seed=None:None),{"a":np.array([0])},np.array([1]),3),
 lambda:m.measure(NS(dt=0,reset=lambda seed=None:None),{"a":np.array([0])},np.array([1]),3),
 lambda:m.measure(brain,{"a":np.array([0])},np.array([1]),True),
 lambda:m.measure(brain,{},np.array([1]),3),lambda:m.measure(brain,{"a":np.array([],dtype=int)},np.array([1]),3),
 lambda:m.measure(brain,{"a":np.array([0])},np.array([],dtype=int),3),
 lambda:m.measure(brain,{"a":np.array([-1])},np.array([1]),3),
 lambda:m.measure(brain,{"a":np.array([0])},np.array([1.5]),3))
print("ok")
