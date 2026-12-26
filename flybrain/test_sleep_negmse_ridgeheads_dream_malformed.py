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
load_pkg("reservoir","reservoir.py","flybrain")
m=load_pkg("sleep","sleep.py","flybrain")
assert m.neg_mse([1,2],[1,4])==-2.0
rh=m.RidgeHeads(lam=0.01); model=rh.fit(np.eye(4),np.array([1.,2,3,4]))
assert rh.size(model)==1 and np.all(np.isfinite(rh.predict(model,np.eye(4))))
assert m.dream([1.,2,3],n=50,seed=0)["blocks"]==3
bad(lambda:m.neg_mse([[1],[2]],[1,2]),lambda:m.neg_mse([float("nan")],[1]),
 lambda:m.neg_mse([True],[1]),lambda:m.neg_mse([],[]),lambda:m.neg_mse("12",[1,2]),
 lambda:m.RidgeHeads(lam=-1),lambda:m.RidgeHeads(lam=float("nan")),lambda:m.RidgeHeads(lam=0),
 lambda:m.RidgeHeads(grow_lam="x"),lambda:rh.fit(np.full((4,2),np.nan),np.ones(4)),
 lambda:rh.fit(np.eye(4),np.ones(3)),lambda:rh.fit(np.ones(4),np.ones(4)),
 lambda:rh.fit(np.eye(4),np.ones(4),init=[]),lambda:rh.predict([],np.eye(4)),
 lambda:rh.predict(model,np.ones((2,3))),lambda:rh.size([]),lambda:rh.size("model"),
 lambda:m.dream([1,float("nan"),3]),lambda:m.dream([[1,2],[3,4]]),lambda:m.dream([1,2,3],n=0),
 lambda:m.dream([1,2,3],n=2.5),lambda:m.dream([1,2,3],seed=-1),lambda:m.dream("123"),
 lambda:m._blocks(m.neg_mse,[1,2],[1],[2],2),lambda:m._blocks(None,[1,2],[1,2],[1,2],2),
 lambda:m._blocks(m.neg_mse,np.ones(10),np.ones(10),np.ones(10),0))
print("ok")
