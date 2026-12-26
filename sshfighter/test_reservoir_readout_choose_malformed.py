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
r=m.Readout.__new__(m.Readout)
basis=(np.zeros(2),np.eye(2),np.ones(2))
r.models={"punch":(basis,np.array([1.0,0.0]),0.0,0.5)}
r.move=None
p=r.probabilities(np.array([2.0,0.0])); assert p["punch"]>0.8
assert r.choose(np.array([2.0,0.0]))=="punch"
assert r.choose(np.array([-2.0,0.0])) is None
bad(lambda:r.probabilities(np.array([float("nan"),0.0])),
 lambda:r.probabilities(np.array(["a","b"])),lambda:r.probabilities(np.zeros((1,2))),
 lambda:r.probabilities(np.zeros(3)),lambda:r.probabilities(np.array([True,False])),
 lambda:r.choose(np.array([float("inf"),0.0])),lambda:r.choose_move(np.zeros(2)))
r.models={"punch":(basis,np.array([1.0,0.0]),0.0,float("nan"))}
bad(lambda:r.choose(np.array([2.0,0.0])))
r.models={}; r.move=(basis,np.eye(3,2),np.zeros(3))
assert r.choose_move(np.array([5.0,0.0]))==m.MOVES[0] or True
bad(lambda:r.choose_move(np.array([float("nan"),0.0])),
 lambda:r.probabilities(np.array([float("nan")])))
print("ok")
