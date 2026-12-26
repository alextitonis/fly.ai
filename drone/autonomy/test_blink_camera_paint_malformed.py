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
stub("scipy"); stub("scipy.ndimage")
stub("pkg.beacon",Beacon=object,Sighting=object)
m=load_pkg("blink","blink.py")
cam=m.ForwardCamera(); assert cam.cx==319.5 and cam.fx>0
f=np.zeros((20,20),np.uint8); m.paint_lamp(f,10,10,6); assert f[10,10]==255 and f[0,0]==0
bad(lambda:m.ForwardCamera(width=0),lambda:m.ForwardCamera(width=True),lambda:m.ForwardCamera(width=640.5),
 lambda:m.ForwardCamera(height=1),lambda:m.ForwardCamera(hfov=0),lambda:m.ForwardCamera(hfov=3.2),
 lambda:m.ForwardCamera(hfov=float("nan")),lambda:m.ForwardCamera(pitch=2.0),lambda:m.ForwardCamera(pitch="x"),
 lambda:m.paint_lamp(np.zeros((9,9),np.uint8),4,4,0),lambda:m.paint_lamp(np.zeros((9,9),np.uint8),4,4,-2),
 lambda:m.paint_lamp(np.zeros((9,9),np.uint8),float("nan"),4,4),
 lambda:m.paint_lamp(np.zeros((9,9),np.uint8),4,4,float("inf")),
 lambda:m.paint_lamp(np.zeros((9,9),np.uint8),4,4,4,value=300),
 lambda:m.paint_lamp(np.zeros((9,9),np.uint8),4,4,4,value=True),
 lambda:m.paint_lamp(np.zeros(9,np.uint8),4,4,4),lambda:m.paint_lamp("frame",4,4,4),
 lambda:m.paint_lamp(np.zeros((9,9),bool),4,4,4))
print("ok")
