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
import os, types
pkg=stub("pkg"); pkg.__path__=[os.path.dirname(os.path.abspath(__file__))]
mj=stub("mujoco"); mj.mjtGeom=types.SimpleNamespace(mjGEOM_CAPSULE=1,mjGEOM_SPHERE=2)
stub("pkg.control",Controller=object)
import numpy as np, pkg.world as m
assert m._segment_gap(np.array([0.,0.]),np.array([2.,0.]),np.array([1.,1.]))==1.0
assert m._segment_gap(np.array([0.,0.]),np.array([0.,0.]),np.array([3.,4.]))==5.0
bad(lambda:m._segment_gap(np.array([np.nan,0.]),np.zeros(2),np.zeros(2)),
 lambda:m._segment_gap(np.zeros(3),np.zeros(2),np.zeros(2)),
 lambda:m._segment_gap(np.zeros(2),np.zeros(2),np.array([np.inf,0.])))
print("ok")
