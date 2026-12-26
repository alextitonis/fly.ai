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
stub("scipy"); stub("scipy.stats",wilcoxon=lambda *a,**k:None)
import numpy as np, robustness_sims as m
assert bool(m.settled(1.0,1.1,1.0)) and m._thirds(np.ones(6),10,0.02)["blank_hz"]==5.0
L,ang=m.pva(np.array([[1.,0.]]),np.array([0.,np.pi/2])); assert L[0]==1.0 and ang[0]==0.0
assert float(m.wrap_deg(190))==-170.0
bad(lambda:m.settled(float("nan"),1,1),lambda:m.settled(1,1,-1),lambda:m._thirds(np.ones(2),10,0.02),
 lambda:m._thirds(np.ones(6),0,0.02),lambda:m._thirds(np.ones(6),10,0),lambda:m._thirds(-np.ones(6),10,0.02),
 lambda:m.pva(np.array([[np.nan,0.]]),np.array([0.,1.])),lambda:m.pva(np.array([[1.,0.]]),np.array([0.])),
 lambda:m.pva(-np.ones((1,2)),np.array([0.,1.])),lambda:m.wrap_deg(float("nan")),lambda:m.wrap_deg(True))
print("ok")
