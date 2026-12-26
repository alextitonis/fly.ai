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
stub("eye")
import numpy as np, video as m
assert m.heat(np.array([0.,1.])).shape==(2,3) and m.font(12) is not None
bad(lambda:m.heat(np.array([np.nan])),lambda:m.heat(np.array([1.5])),lambda:m.heat(np.array([-0.1])),
 lambda:m.heat(np.array([])),lambda:m.font(0),lambda:m.font(-3),lambda:m.font(True),lambda:m.font(12,bold="yes"))
print("ok")
