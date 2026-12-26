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
stub("jepa",CAMS=(),SAMPLE_S=0.2); stub("jepa_fit",CLOSE=0.8,CMD_SCALE=None,MODELS=None,build_model=object)
import numpy as np, jepa_guard as m
i,c,u,ang=m.pick(np.random.default_rng(0),np.array([[0.,0.]]),10.0); assert i==0
bad(lambda:m.pick(np.random.default_rng(0),np.zeros((0,2)),10),lambda:m.pick(np.random.default_rng(0),np.array([[np.nan,0.]]),10),
 lambda:m.pick(np.random.default_rng(0),np.zeros((2,3)),10),lambda:m.pick(np.random.default_rng(0),np.zeros((1,2)),1.0),
 lambda:m.pick(np.random.default_rng(0),np.zeros((1,2)),True),lambda:m.pick(np.random.default_rng(0),np.zeros((1,2)),float("inf")))
print("ok")
