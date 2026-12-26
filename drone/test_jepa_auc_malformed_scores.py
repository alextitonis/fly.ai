import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m
import pathlib;stub("jepa",CAMS=[],DATA=pathlib.Path("/tmp"),logging_sim=None);stub("sklearn")
stub("sklearn.metrics",roc_auc_score=lambda y,s:float(np.mean([p>n for p in s[y==1] for n in s[y==0]])))
import jepa_surprise as j
assert j.auc(np.array([2.,3]),np.array([0.,1]))==1.0
for fn in (lambda:j.auc(np.array([]),np.array([1.])),lambda:j.auc(np.array([float("nan")]),np.array([1.])),
 lambda:j.auc(np.ones((2,2)),np.array([1.])),lambda:j.auc(np.array([True]),np.array([1.]))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
