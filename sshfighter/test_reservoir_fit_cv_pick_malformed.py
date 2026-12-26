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
Z=np.random.default_rng(0).normal(size=(30,3))
acts=np.array([-1,0,1]*10); r=np.arange(30,dtype=float)
W,b=m.fit_moves(Z,acts,r,1.0); assert W.shape==(3,3)
assert m.pick({(5,0.1):(0.7,None),(20,0.1):(float("nan"),None)})==(5,0.1)
per=[(Z[:15],acts[:15],r[:15],np.zeros((15,4))),(Z[15:],acts[15:],r[15:],np.zeros((15,4)))]
out=m.cv_moves(per,lambda mm:mm[0],[(None,1.0)])
assert (None,1.0) in out
bad(lambda:m.fit_moves(Z,acts,r,-1),lambda:m.fit_moves(Z,acts,r,float("nan")),
 lambda:m.fit_moves(Z,np.array([2]*30),r,1.0),lambda:m.fit_moves(Z,acts,r[:10],1.0),
 lambda:m.fit_moves(Z[:,0],acts,r,1.0),
 lambda:m.fit_moves(np.full_like(Z,np.nan),acts,r,1.0),
 lambda:m.pick({}),lambda:m.pick({"a":("x",None)}),lambda:m.pick([]),
 lambda:m.cv_moves(per,lambda mm:mm[0],[]),
 lambda:m.cv_moves(per,lambda mm:mm[0],[(None,float("nan"))]),
 lambda:m.cv_moves(per,None,[(None,1.0)]),lambda:m.cv_moves([],lambda mm:mm[0],[(None,1.0)]),
 lambda:m.cv_moves([(Z,acts,np.full(30,np.nan),None)]*2,lambda mm:mm[0],[(None,1.0)]))
print("ok")
