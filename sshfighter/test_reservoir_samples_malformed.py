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
def save(name,X,R,attack):
    p=d/name; np.savez(p,X=X,rows=R,attack=attack); return p
R=np.zeros((3,len(m.COLS)),np.float32)
R[0,m.C["punch"]]=1; R[0,m.C["actionable"]]=1; R[0,m.C["fight"]]=1
R[0,m.C["opp_x"]]=10; R[1,m.C["connected"]]=1
p=save("a.npz",np.zeros((3,4),np.float32),R,np.array(["none","punch","none"]))
xs,dist,ys=m.press_samples(p,"punch")
assert len(xs)==1 and dist[0]==10 and ys[0]==1.0
R2=np.zeros((32,len(m.COLS)),np.float32)
R2[:,m.C["fight"]]=1; R2[0,m.C["move_start"]]=1; R2[:,m.C["you_hp"]]=100; R2[:,m.C["opp_hp"]]=100
R2[30,m.C["opp_hp"]]=90
p2=save("b.npz",np.zeros((32,4),np.float32),R2,np.array(["none"]*32))
xs,acts,rewards,game=m.move_samples(p2)
assert len(xs)==1 and rewards[0]==10.0
bad(lambda:m.press_samples(p,"jump"),lambda:m.press_samples(p,""),
 lambda:m.press_samples(d/"missing.npz","punch"),lambda:m.press_samples(123,"punch"),
 lambda:m.move_samples(d/"missing.npz"))
bad(lambda:m.press_samples(save("c.npz",np.zeros((3,4)),np.zeros((3,5)),np.array(["none"]*3)),"punch"))
bad(lambda:m.press_samples(save("e.npz",np.full((3,4),np.nan),R,np.array(["none"]*3)),"punch"))
bad(lambda:m.move_samples(save("f.npz",np.zeros((32,4)),R2,np.array(["none"]*3))))
R3=R2.copy(); R3[0,m.C["you_hp"]]=np.nan
bad(lambda:m.move_samples(save("g.npz",np.zeros((32,4)),R3,np.array(["none"]*32))))
print("ok")
