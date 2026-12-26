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
assert m.signflip_p([1.,1.,1.])==0.25 and m.signflip_p_int([1,1,1])==0.25 and m.wilcoxon_p([0.,0.])==1.0
bad(lambda:m.signflip_p([]),lambda:m.signflip_p([1.,np.nan]),lambda:m.signflip_p([[1.,2.]]),
 lambda:m.signflip_p_int([1.5,2]),lambda:m.signflip_p_int([]),lambda:m.signflip_p_int([np.inf]),
 lambda:m.wilcoxon_p([]),lambda:m.wilcoxon_p([np.nan,1.]))
print("ok")
