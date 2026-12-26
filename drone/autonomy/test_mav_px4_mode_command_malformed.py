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

sent=[]
io=m.MavLinkIO.__new__(m.MavLinkIO); io.c=NS(target_system=1,target_component=1,mav=NS(command_long_send=lambda *a:sent.append(a)))
assert m.px4_mode((6<<16)|(2<<24))==(6,2); io.command(400,1.0); assert sent
bad(lambda:m.px4_mode(-1),lambda:m.px4_mode(True),lambda:m.px4_mode(1.5),lambda:m.px4_mode(2**32),lambda:m.px4_mode("6"),
 lambda:io.command(-1),lambda:io.command(True),lambda:io.command(70000),lambda:io.command(1,*range(8)),
 lambda:io.command(1,float("nan")),lambda:io.command(1,True),lambda:io.command(1,"x"))
print("ok")
