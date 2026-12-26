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
stub("flybrain",FlyBrain=object); stub("flytalk",rewire=lambda *a,**k:None)
stub("hear",STOP_SPIKES=4,ear=lambda *a:None,rolling=lambda *a:None)
stub("pilot",CAP=0.8,ESCAPE_SPIKES=4,ESCAPE_WINDOW=10,GROUPS=[],WINDOW=10,Pilot=object)
stub("sim",ARENA=1,DroneSim=object)
import chirp as m
assert m.on_at("steady",5) and m.on_at("25 Hz",0) and not m.on_at("25 Hz",1)
assert abs(m.bits(np.array([0,0,1,1]),np.array([0,0,1,1]))-1)<1e-9
assert m.rhythm(np.ones((2,8))).shape==(2,4)
assert m.alert_score(np.array([0,1,0,1]),np.array([0,1]),1)["balanced"]==1.0
bad(lambda:m.on_at("nope",0),lambda:m.on_at("steady",-1),lambda:m.on_at("steady",1.5),
 lambda:m.on_at("steady",True),lambda:m.bits(np.array([0,-1]),np.array([0,1])),
 lambda:m.bits(np.array([0,1]),np.array([0,2])),lambda:m.bits(np.array([0,1]),np.array([0])),
 lambda:m.bits(np.array([0,1],bool),np.array([0,1])),lambda:m.bits(np.array([]),np.array([])),
 lambda:m.rhythm(np.full((2,8),np.nan)),lambda:m.rhythm(np.ones(8)),lambda:m.rhythm(np.ones((2,1))),
 lambda:m.rhythm(np.ones((2,8),bool)),lambda:m.alert_score(np.array([0,1]),np.array([0,1]),2),
 lambda:m.alert_score(np.array([0,1,0]),np.array([0,1]),1),
 lambda:m.alert_score(np.array([0,0,0,0]),np.array([0,0]),0))
print("ok")
