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
io=m.MavLinkIO.__new__(m.MavLinkIO); io.c=NS(target_system=1,target_component=1,mav=NS(command_long_send=lambda *a:sent.append(a),param_set_send=lambda *a:sent.append(a)))
io.set_mode(6,0); io.arm(True); assert len(sent)==2
bad(lambda:io.set_mode(-1),lambda:io.set_mode(256),lambda:io.set_mode(6,1.5),lambda:io.set_mode(True),
 lambda:io.arm(1),lambda:io.arm("yes"),lambda:io.set_param("",1.0),lambda:io.set_param("X"*17,1.0),
 lambda:io.set_param("P",float("nan")),lambda:io.set_param("P",True),lambda:io.set_param("P",2**31),lambda:io.set_param(3,1.0))
print("ok")
