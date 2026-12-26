import sys,types,numpy as np
f=types.ModuleType("flybrain");f.FlyBrain=object;sys.modules["flybrain"]=f
eyes=types.ModuleType("flybrain.eyes")
class Eyes:
 def __init__(self,az): pass
 def drive(self,blobs): return np.zeros(2)
eyes.Eyes=Eyes;eyes.blob_for=lambda *a:None;sys.modules["flybrain.eyes"]=eyes;f.eyes=eyes
import experiment as e
class B:
 dt=1.0;n=2;azimuth=np.zeros(2);groups={"g":np.array([0])}
 def reset(self,seed): pass
 def step(self,drive=None): return np.array([0])
assert e.run(B(),lambda t:[],"blank")=={"g":1.0}
def mk(**kw):
 b=B()
 for k,v in kw.items(): setattr(b,k,v)
 return b
nan=float("nan")
for fn in (lambda:e.run(mk(groups={}),lambda t:[],"x"),lambda:e.run(B(),lambda t:"blob","x"),
 lambda:e.run(B(),None,"x"),lambda:e.run(B(),lambda t:[],123),lambda:e.run(mk(dt=nan),lambda t:[],"x"),
 lambda:e.run(mk(groups={"g":np.array([9])}),lambda t:[],"x"),lambda:e.run(mk(groups={"g":np.array([],int)}),lambda t:[],"x")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
