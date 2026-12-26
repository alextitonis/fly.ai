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

io=NS(boot_ms=1000,armed=False)
v=m.MavVehicle(io,period=0.02,home=[1.0,2.0]); assert v.home.shape==(2,)
v.parked=False; v.take_off(3.0)
bad(lambda:m.MavVehicle(io,period=0),lambda:m.MavVehicle(io,period=float("nan")),lambda:m.MavVehicle(io,period=True),
 lambda:m.MavVehicle(io,home=[1.0]),lambda:m.MavVehicle(io,home=[1.0,float("inf")]),lambda:m.MavVehicle(io,home="ab"),
 lambda:v.take_off(0),lambda:v.take_off(-1),lambda:v.take_off(float("nan")),lambda:v.take_off(True))
print("ok")
