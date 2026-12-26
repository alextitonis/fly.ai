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
from pathlib import Path
from types import SimpleNamespace as NS
stub("pkg.sim_backend",HERE=Path("/tmp"),PatrolWorld=object,SimBattery=object,SimBeacon=object,SimDock=object,SimDownCamera=object,SimGps=object,SimMotion=object,SimPadFinder=object,SimTruthDetector=object,SimVehicle=object,_footprint=lambda *a:1.0)
stub("pkg.core",Hardware=object); stub("pkg.energy",EnergyPolicy=object); stub("pkg.localize",FusedLocalizer=object)
stub("pkg.mission",Mission=object,MissionConfig=object); stub("pkg.patrol",Lawnmower=object)
stub("pkg.run_sim",MATCH={},ScoredReporter=object); stub("pkg.steer",PlainSteer=object)
stub("pkg.team",LAYER=1.0,SimBus=object,SimLink=object,TeamAgent=object,TeamReporter=object,TeamRoute=object,TeamVehicle=object,pad_offsets=lambda n:[],station_clear=lambda o:1.0)
stub("pkg.udp_link",DEFAULT_GROUP="x",UdpLink=object,pick_free_udp_port=lambda:1)
m=load_pkg("run_team","run_team.py")

assert m._down_window(15)==(300.0,600.0); assert m._down_window(3)==(60.0,120.0)
assert m._worker_error(1,RuntimeError("x"))["i"]==1
bad(lambda:m._down_window(0),lambda:m._down_window(-5),lambda:m._down_window(float("nan")),lambda:m._down_window(True),
 lambda:m._worker_error(-1,RuntimeError()),lambda:m._worker_error(True,RuntimeError()),lambda:m._worker_error(0,"boom"))
print("ok")
