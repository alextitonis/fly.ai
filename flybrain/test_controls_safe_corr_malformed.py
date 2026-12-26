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
import os
pkg=stub("pkg"); pkg.__path__=[os.path.dirname(os.path.abspath(__file__))]
stub("pkg.brain",FlyBrain=object)
import numpy as np, pkg.controls as m
assert abs(m._safe_corr(np.array([1.,2.,3.]),np.array([2.,4.,6.]))-1.0)<1e-9
assert np.isnan(m._safe_corr(np.array([1.]),np.array([1.])))
bad(lambda:m._safe_corr(np.array([1.,2.]),np.array([1.,2.,3.])),
 lambda:m._safe_corr(np.array([[1.,2.]]),np.array([[1.,2.]])),
 lambda:m._safe_corr(np.array([1.,np.nan]),np.array([1.,2.])),
 lambda:m._safe_corr(np.array([1.,np.inf]),np.array([1.,2.])))
print("ok")
