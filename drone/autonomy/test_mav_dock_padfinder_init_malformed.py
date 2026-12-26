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
stub("pymavlink",mavutil=NS(mavlink=NS(MAV_CMD_DO_SET_MODE=176,MAV_MODE_FLAG_CUSTOM_MODE_ENABLED=1,MAV_CMD_COMPONENT_ARM_DISARM=400,MAV_PARAM_TYPE_INT32=6,MAV_PARAM_TYPE_REAL32=9,MAV_FRAME_LOCAL_NED=1,MAV_MODE_FLAG_SAFETY_ARMED=128)))
stub("pkg.core",Battery=object,Command=object,Dock=object,GpsFix=object,GpsSensor=object,Motion=object,MotionSensor=object,Vehicle=object,wrap=lambda x:x)
stub("pkg.geo",HomeFrame=object); stub("pkg.land",PadFinder=object)
m=load_pkg("mav_backend","mav_backend.py")

v=NS(parked=True,pad_error=0.1)
assert m.MavDock(v).docked(); assert m.MavPadFinder(v).pixels==640
bad(lambda:m.MavDock(v,contacts=0),lambda:m.MavDock(v,contacts=float("nan")),lambda:m.MavDock(v,contacts=True),
 lambda:m.MavPadFinder(v,hfov=0),lambda:m.MavPadFinder(v,hfov=3.2),lambda:m.MavPadFinder(v,hfov=float("nan")),
 lambda:m.MavPadFinder(v,marker=0),lambda:m.MavPadFinder(v,pixels=0),lambda:m.MavPadFinder(v,pixels=640.5),
 lambda:m.MavPadFinder(v,min_px=-1))
print("ok")
