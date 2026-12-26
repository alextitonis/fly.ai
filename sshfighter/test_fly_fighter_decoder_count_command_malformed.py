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
stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",Eyes=object,FeatureDetectors=object,blob_for=lambda dx,size,w:(dx,size,w))
stub("reservoir",EXPLORE_P=0.0,MOVE_EXPLORE=0,MOVE_HOLD=0,Featurizer=object,Readout=object,Recorder=object)
import fly_fighter as m
GROUPS={g:np.array([i]) for i,g in enumerate(["steer_L","steer_R","forward_L","forward_R","backward_L","backward_R","escape_L","escape_R","punch_L","punch_R","kick_L","kick_R"])}

d=m.Decoder(GROUPS,12); d.observe([np.array([0,2])])
assert d.count("steer_L")[0]==1; assert d.command(1,10.0)["t"]=="input"
bad(lambda:d.count(),lambda:d.count("bogus"),lambda:d.count("steer_L",window=0),lambda:d.count("steer_L",window=-1),
 lambda:d.count("steer_L",window=True),lambda:d.command(0,10.0),lambda:d.command(2,10.0),lambda:d.command(True,10.0),
 lambda:d.command(1,float("nan")),lambda:d.command(1,-1))
print("ok")
