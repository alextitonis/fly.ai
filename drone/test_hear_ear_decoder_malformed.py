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
def load_pkg(modname,filename,pkg="pkg"):
    import importlib.util
    parts=pkg.split(".")
    for i in range(len(parts)):
        q=".".join(parts[:i+1])
        if q not in sys.modules:
            p=types.ModuleType(q); p.__path__=[]; sys.modules[q]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m

import numpy as np
stub("flybrain",FlyBrain=object); stub("flytalk",rewire=lambda *a,**k:None)
stub("pilot",ESCAPE_SPIKES=4,ESCAPE_WINDOW=10,GROUPS=[],TURN_GAIN=1.0,WIND_DN=[],WIND_TURN=1.0,WINDOW=10)
import hear as m
class Brain:
    cell_type=np.array(["JO-A","JO-B","PAM01","PPL101"])
    def cells(self,types,side=None): return np.array([i for i,t in enumerate(self.cell_type) if t in types])
b=Brain(); assert m.ear(b,"JO-A","L").tolist()==[0]
assert m.dopamine_types(b)==["PAM01","PPL101"]
X=np.vstack([np.zeros((10,2)),np.ones((10,2))]); y=np.array([0]*10+[1]*10)
assert m.decoder(X,y)==1.0
bad(lambda:m.ear(b,"JO-Z","L"),lambda:m.ear(b,"JO-A","X"),lambda:m.ear(b,None,"L"),
 lambda:m.ear(object(),"JO-A","L"),lambda:m.dopamine_types(object()),
 lambda:m.decoder(np.full((20,2),np.nan),y),lambda:m.decoder(X,np.where(y,-1,0)),
 lambda:m.decoder(X,y.astype(bool)),lambda:m.decoder(X,y[:5]),lambda:m.decoder(X,np.zeros(20,int)),
 lambda:m.decoder(X,y,folds=1),lambda:m.decoder(X,y,folds=2.5),lambda:m.decoder(X,y,folds=99),
 lambda:m.decoder(X,y,lam=-1),lambda:m.decoder(X,y,lam=float("inf")),lambda:m.decoder(np.ones(20),y))
print("ok")
