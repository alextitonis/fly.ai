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
stub("sim",CRUISE=1.0,DroneSim=object,Thing=object)
stub("brainview",BrainView=object)
stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",FeatureDetectors=object)
import numpy as np
from collections import deque
import pilot as m
p=m.Pilot.__new__(m.Pilot); p.hist=deque([np.ones(len(m.GROUPS))]); p.jump_until=-1.0
assert p.count("steer_L")==1.0 and set(p.command(0.0,1.0))=={"forward","climb","yaw_rate"}
bad(lambda:p.count(),lambda:p.count("nope"),lambda:p.count("steer_L",window=0),
 lambda:p.count("steer_L",window=-2),lambda:p.count("steer_L",window=True),lambda:p.count("steer_L",window=1.5),
 lambda:p.command(float("nan"),1.0),lambda:p.command(0.0,float("inf")),lambda:p.command(True,1.0))
print("ok")
