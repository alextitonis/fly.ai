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
stub("pkg.brain",FlyBrain=object)
m=load_pkg("controls","controls.py")
rep=m.ControlReport("weight_shuffle",0,10,10,1,0,0.9,0.8,True,True,True,True); assert "nnz 10->10" in str(rep)
class Brain:
 batch=1; n=3; dt=0.1
 def __init__(self): self.resets=0
 def reset(self,seed): self.resets+=1
 def step(self): return np.array([0])
b=Brain(); rates=m.blank_rates(b,10,[0],warm=1); assert rates.shape==(3,1) and rates[0,0]==10.0
bad(lambda:m.ControlReport("",0,1,1,0,0,0,0,True,True,True,True),
 lambda:m.ControlReport("x",True,1,1,0,0,0,0,True,True,True,True),
 lambda:m.ControlReport("x",0,-1,1,0,0,0,0,True,True,True,True),
 lambda:m.ControlReport("x",0,1,1,0,0,float("inf"),0,True,True,True,True),
 lambda:m.ControlReport("x",0,1,1,0,0,1.5,0,True,True,True,True),
 lambda:m.ControlReport("x",0,1,1,0,0,0,0,"yes",True,True,True),
 lambda:m.blank_rates(b,True,[0]),lambda:m.blank_rates(b,10.5,[0]),lambda:m.blank_rates(b,10,[0],warm=1.5),
 lambda:m.blank_rates(b,10,[True]),lambda:m.blank_rates(b,10,[0.5]),lambda:m.blank_rates(b,10,[]),
 lambda:m.blank_rates(b,10,"0"),lambda:m.blank_rates(b,10,[-1]),lambda:m.blank_rates(None,10,[0]))
print("ok")
