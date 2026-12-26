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
stub("mujoco",mju_quat2Mat=lambda *a:None)
stub("forest",ForestSim=object,EYE_FOVY=90.0)
stub("pkg.core",Battery=object,Camera=object,Command=object,Detection=object,Dock=object,GpsFix=object,
 GpsSensor=object,Hardware=object,Motion=object,MotionSensor=object,Pose=object,Vehicle=object,wrap=lambda x:x)
stub("pkg.detect",Detector=object); stub("pkg.beacon",Beacon=object,Sighting=object); stub("pkg.land",PadFinder=object)
m=load_pkg("sim_backend","sim_backend.py")
assert m._footprint(np.array([0.,0.,2.]),NS(hfov=1.0))>0
bad(lambda:m._footprint(np.array([0.,0.,float("nan")]),NS(hfov=1.0)),
 lambda:m._footprint(np.array([0.,0.,-1.]),NS(hfov=1.0)),
 lambda:m._footprint(np.array([0.,0.]),NS(hfov=1.0)),
 lambda:m._footprint(np.array([0.,0.,2.]),NS(hfov=float("nan"))),
 lambda:m._footprint(np.array([0.,0.,2.]),NS(hfov=3.2)),
 lambda:m.sim_hardware(-1,60,60),lambda:m.sim_hardware(True,60,60),
 lambda:m.sim_hardware(1,0,60),lambda:m.sim_hardware(1,60,float("nan")),
 lambda:m.sim_hardware(1,60,60,gps_lost_at=-1),lambda:m.sim_hardware(1,60,60,camera=()))
print("ok")
