import sys, types, numpy as np
scipy=types.ModuleType("scipy"); sys.modules["scipy"]=scipy
opt=types.ModuleType("scipy.optimize"); opt.minimize=lambda *a,**k: None; sys.modules["scipy.optimize"]=opt
spec=types.ModuleType("scipy.special"); spec.expit=lambda z: z; sys.modules["scipy.special"]=spec
stats=types.ModuleType("scipy.stats")
def rankdata(a):
    a=np.asarray(a,float); order=np.argsort(a); ranks=np.empty(len(a),float); ranks[order]=np.arange(1,len(a)+1); return ranks
stats.rankdata=rankdata; sys.modules["scipy.stats"]=stats
import reservoir
assert reservoir.auc(np.array([1,0]),np.array([0.9,0.1]))==1.0
assert len(list(reservoir.folds(10,k=5)))==5
for y,s in [(np.array([1,2]),np.array([0.9,0.1])),(np.array([1,0]),np.array([float("nan"),0.1])),(np.array([1]),np.array([0.9,0.1]))]:
    try:
        reservoir.auc(y,s); raise AssertionError((y,s))
    except ValueError: pass
for args,kw in [((0,),{}),((-3,),{}),((10,),{"k":1}),((10,),{"k":0}),((10,),{"groups":np.zeros(3)}),((True,),{})]:
    try:
        list(reservoir.folds(*args,**kw)); raise AssertionError((args,kw))
    except ValueError: pass
print("ok")
