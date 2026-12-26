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
def bad_exit(*fns):
    for fn in fns:
        try: fn()
        except (ValueError,SystemExit): continue
        raise AssertionError("no ValueError/SystemExit")

import numpy as np
class Trace:
    def __init__(self,brain,types=None,tau=None,aggregate=None): pass
stub("flybrain"); stub("flybrain.reservoir",Trace=Trace,
     auc=lambda y,s:0.5,bases_for=lambda X,ks:{k:None for k in ks},
     fit_logistic=lambda X,y,lam:(np.zeros(X.shape[1]),0.0),
     fit_ridge=lambda X,y,lam:(np.zeros(X.shape[1]),0.0),
     project=lambda b,X:(X-b[0])@b[1]/b[2] if isinstance(b,tuple) else X)
import reservoir as m
import tempfile
from pathlib import Path
d=Path(tempfile.mkdtemp())
rec=m.Recorder(d,"match1")
st={"frame":0,"phase":"fight","you":{"x":0,"hp":100},"opp":{"x":10,"hp":100}}
rec.add(st,{"punch":True},np.zeros(3),move_rel=1,move_start=True)
rec.save(); rec.save()
assert (d/"match1.npz").exists()
bad(lambda:rec.add(st,{},np.zeros(3)))
bad(lambda:m.Recorder(d,"../evil"),lambda:m.Recorder(d,"a/b"),lambda:m.Recorder(d,""),
 lambda:m.Recorder("", "m1"),lambda:m.Recorder(123,"m1"))
rec2=m.Recorder(d,"match2")
bad(lambda:rec2.add([],{},np.zeros(3)),lambda:rec2.add(st,[],np.zeros(3)),
 lambda:rec2.add(st,{},np.array([float("nan"),0,0])),
 lambda:rec2.add(st,{},np.zeros((2,3))),lambda:rec2.add(st,{},["a","b"]),
 lambda:rec2.add(st,{},np.array([True,False])),
 lambda:rec2.add(st,{},np.zeros(3),move_rel=2),
 lambda:rec2.add(st,{},np.zeros(3),move_rel=True),
 lambda:rec2.add(st,{},np.zeros(3),move_start="yes"),
 lambda:rec2.add(st,{},np.zeros(3),jump_random=1))
assert rec2.X==[] and rec2.rows==[]
rec2.save()
print("ok")
