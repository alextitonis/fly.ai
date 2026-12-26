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
stub("scipy"); stub("scipy.sparse"); stub("scipy.stats",wilcoxon=lambda *a,**k:None)
import numpy as np, analysis as m
assert m.wilcoxon_p([0.,0.])==1.0 and m.holm_adjust([0.01,0.04])==[0.02,0.04]
assert m.summarize([2.])==(2.0,0.0,0.0)
bad(lambda:m.wilcoxon_p([]),lambda:m.wilcoxon_p([np.nan,1.]),lambda:m.holm_adjust([]),
 lambda:m.holm_adjust([1.5]),lambda:m.holm_adjust([np.nan]),lambda:m.summarize([]),lambda:m.summarize([np.inf,1.]))
print("ok")
