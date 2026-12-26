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
stub("pkg.core",Hardware=object); stub("pkg.energy",EnergyPolicy=object)
stub("pkg.land",Lander=object,TrackedPad=object); stub("pkg.localize",FusedLocalizer=object)
stub("pkg.mav_backend",MavBattery=object,MavDock=object,MavGps=object,MavLinkIO=object,MavMotion=object,MavPadFinder=object,MavVehicle=object)
stub("pkg.mission",Mission=object,MissionConfig=object); stub("pkg.patrol",Lawnmower=object)
stub("pkg.report",Reporter=object); stub("pkg.steer",PlainSteer=object)
m=load_pkg("run_px4","run_px4.py")
got=[]; io=NS(set_param=lambda n,v:got.append((n,v)))
m.setup(io,180.0); assert got and got[0][0]=="SIM_BAT_DRAIN"
bad(lambda:m.setup(io,0),lambda:m.setup(io,float("nan")),lambda:m.setup(io,True),lambda:m.setup(io,"180"),
 lambda:m.score(True),lambda:m.score(8.0),lambda:m.score("8"),lambda:m.score(None))
print("ok")
