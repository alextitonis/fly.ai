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
import numpy as np, jepa as m
assert abs(m._wrap(0.5)-0.5)<1e-12 and set(m.world_for(3,"brain"))=={"fire","decoys"}
bad(lambda:m._wrap(float("nan")),lambda:m._wrap(float("inf")),lambda:m._wrap(True),
 lambda:m.world_for(3,"bogus"),lambda:m.world_for(-1,"brain"),lambda:m.world_for(True,"brain"),lambda:m.world_for(1.5,"random"))
print("ok")
