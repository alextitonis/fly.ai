import sys,types,numpy as np
f=types.ModuleType("flybrain");f.FlyBrain=object;sys.modules["flybrain"]=f
eyes=types.ModuleType("flybrain.eyes")
class Eyes:
 def __init__(self,az): pass
 def drive(self,blobs): return np.zeros(2)
eyes.Eyes=Eyes;eyes.blob_for=lambda *a:None;sys.modules["flybrain.eyes"]=eyes;f.eyes=eyes
import sweep as s
class B:
 dt=0.5;n=2;azimuth=np.zeros(2);side=np.array(["L","R"])
 def reset(self,seed): pass
 def step(self,drive=None): return np.array([0])
rates,overall=s.run(B(),lambda t:[],{"g":np.array([0])})
assert rates=={"g":2.0} and s.sides(B()).tolist()==["L","R"]
nan=float("nan")
for fn in (lambda:s.run(B(),lambda t:[],{"g":np.array([0])},seed=-1),
 lambda:s.run(B(),lambda t:[],{"g":np.array([0])},seed=True),lambda:s.run(B(),None,{"g":np.array([0])}),
 lambda:s.run(B(),lambda t:"x",{"g":np.array([0])}),lambda:s.run(B(),lambda t:[],{}),
 lambda:s.run(B(),lambda t:[],{"g":np.array([9])}),lambda:s.sides(type("X",(),{"n":3,"side":np.array(["L"])})())):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
