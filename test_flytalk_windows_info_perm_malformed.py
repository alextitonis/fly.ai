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
stub("flybrain",FlyBrain=object); stub("flybrain.reservoir",Readout=object,Trace=object,folds=object)
import numpy as np, flytalk as f
assert f.windows(0.02)==(25,50) and abs(f.info_bits(np.eye(2))-1.0)<1e-9
assert 0 < f.perm_greater(np.array([2.,3.]),np.array([0.,1.]),n=20) <= 1
bad(lambda:f.windows(0),lambda:f.windows(-0.02),lambda:f.windows(float("nan")),lambda:f.windows(True),
 lambda:f.info_bits(np.zeros((2,2))),lambda:f.info_bits(np.array([[1.,-1.],[0.,1.]])),
 lambda:f.info_bits(np.full((2,2),np.nan)),lambda:f.info_bits(np.ones((2,3))),
 lambda:f.perm_greater(np.array([]),np.array([1.])),lambda:f.perm_greater(np.array([np.nan]),np.array([1.])),
 lambda:f.perm_greater(np.array([1.]),np.array([0.]),n=0),lambda:f.perm_greater(np.array([1.]),np.array([0.]),seed=-1))
print("ok")
