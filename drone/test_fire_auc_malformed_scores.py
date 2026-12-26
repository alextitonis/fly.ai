import sys, types, numpy as np
for name in ("cv2","gestures","flytalk"):
    sys.modules[name]=types.ModuleType(name)
sys.modules["flytalk"].rewire=lambda *a,**k: None
fb=types.ModuleType("flybrain"); fb.FlyBrain=object; sys.modules["flybrain"]=fb
import fire
assert fire.auc(np.array([0.9,0.1]),np.array([True,False]))==1.0
for score,y in [(np.array([float("nan"),0.1]),np.array([True,False])),(np.array([0.9,0.1]),np.array([True,True])),
                (np.array([0.9]),np.array([True,False])),(np.array([]),np.array([],bool))]:
    try:
        fire.auc(score,y); raise AssertionError((score,y))
    except ValueError: pass
for reps in (0,-1,True,2.5):
    try:
        fire.boot([np.array([0.9,0.1])],np.array([True,False]),np.array([0,1]),reps=reps); raise AssertionError(reps)
    except ValueError: pass
print("ok")
