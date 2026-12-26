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
from collections import namedtuple
Thing=namedtuple("Thing",["kind","bearing","distance","size"])
pil=stub("PIL"); stub("PIL.Image"); stub("PIL.ImageDraw"); stub("PIL.ImageFont")
stub("eyes",PixelEyes=object); stub("events",Events=object)
stub("flybrain",FlyBrain=object); stub("flybrain.eyes",FeatureDetectors=object)
stub("flytalk",rewire=lambda *a,**k:None)
stub("follow",TURN_GAIN=1.5,FollowPilot=object,FollowSenses=object)
stub("pilot",Pilot=object)
stub("sim",DroneSim=object,Thing=Thing); stub("sim.world",BEACONS=[])
import predict as m
tr=m.Tracker(); tr.move({"forward":1.0,"yaw_rate":0.0},0.5); assert np.allclose(tr.pose,[0.5,0])
tr.see(Thing("leader",0.0,2.0,0.1),0.02); assert tr.guess() is not None
tr.unseen(0.1); assert tr.aim(tr.guess()).distance>0
bad(lambda:tr.move({"forward":float("nan"),"yaw_rate":0},0.1),
 lambda:tr.move({"forward":1},0.1),lambda:tr.move({"forward":1,"yaw_rate":0},-0.1),
 lambda:tr.move({"forward":1,"yaw_rate":0},0),lambda:tr.move("cmd",0.1),
 lambda:tr.see(Thing("leader",0,-1,0.1),0.02),lambda:tr.see(Thing("leader",float("nan"),1,0.1),0.02),
 lambda:tr.see(Thing("leader",0,1,0),0.02),lambda:tr.see(object(),0.02),
 lambda:tr.unseen(-1),lambda:tr.unseen(float("inf")),lambda:tr.aim(Thing("leader",0,-1,0.1)),
 lambda:m.Tracker().self_only())
print("ok")
