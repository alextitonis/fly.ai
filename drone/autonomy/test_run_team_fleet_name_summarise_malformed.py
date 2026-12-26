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

assert m.fleet_name(NS(mode="team",drones=3,seed=9900))=="team3_9900"
row=dict(found_n=2,targets=3,t_confirm_n=2,t_confirm_s=10.0,false=0,close=1,mean_age=40.0,min_sep=1.5,failed=[])
assert m._summarise([row])["confirmed"]==2
bad(lambda:m.fleet_name(NS(mode="bogus",drones=3,seed=1)),lambda:m.fleet_name(NS(mode="team",drones=0,seed=1)),
 lambda:m.fleet_name(NS(mode="team",drones=3,seed=-1)),lambda:m.fleet_name(NS(mode="team",drones=True,seed=1)),
 lambda:m._summarise([]),lambda:m._summarise("x"),lambda:m._summarise([dict(row,found_n=-1)]),
 lambda:m._summarise([dict(row,mean_age=float("nan"))]),lambda:m._summarise([dict(row,targets=True)]))
print("ok")
