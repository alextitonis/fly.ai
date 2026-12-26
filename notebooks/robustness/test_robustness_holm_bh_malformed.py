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
assert np.allclose(m.holm([0.01,0.04]),[0.02,0.04]) and np.allclose(m.bh([0.01,0.04]),[0.02,0.04])
bad(lambda:m.holm([]),lambda:m.holm([np.nan]),lambda:m.holm([-0.1]),lambda:m.holm([1.5]),lambda:m.holm([[0.1,0.2]]),
 lambda:m.bh([]),lambda:m.bh([np.inf]),lambda:m.bh([2.0]))
print("ok")
