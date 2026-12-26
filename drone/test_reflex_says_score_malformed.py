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
stub("cv2"); stub("gestures",GESTURES=["still","swipe left","swipe right","swipe up","swipe down","push","pull"])
stub("flybrain",FlyBrain=object)
import reflex as m
assert m.says(np.array([10.,-10,0]))==["right","left","straight"]
sig=np.array([0.,-10,10,0,0,0,0]); y=np.arange(7)
r=m.score(sig,y); assert r["turns_right_way"]==1.0 and r["still_turns"]==0.0
bad(lambda:m.says(np.array([float("nan")])),lambda:m.says(np.array([float("inf")])),
 lambda:m.says(np.array([True])),lambda:m.says("right"),lambda:m.says(np.array([])),
 lambda:m.says(np.ones((2,2))),lambda:m.score(np.full(7,np.nan),y),
 lambda:m.score(sig,y[:3]),lambda:m.score(sig,np.array([0,1,2,3,4,5,-1])),
 lambda:m.score(sig,np.array([0,1,2,3,4,5,7])),lambda:m.score(sig,np.zeros(7,bool)),
 lambda:m.score(sig,np.zeros(7)),lambda:m.score(sig,y.astype(float)))
print("ok")
