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
import reservoir as m
rng=np.random.default_rng(0); X=rng.normal(size=(30,4)); y=(X[:,0]>0).astype(int)
bases=m.bases_for(X,[None,2]); assert m.project(bases[2],X).shape==(30,2)
w,b=m.fit_logistic(X,y,0.1); assert np.all(np.isfinite(w))
ro=m.Readout.fit(X,y,kind="logistic",components=(2,),lambdas=(0.1,))
assert 0<=ro.predict(X[0])<=1
bad(lambda:m.bases_for(X,[-1]),lambda:m.bases_for(X,[0]),lambda:m.bases_for(X,[True]),
 lambda:m.bases_for(X,[2.5]),lambda:m.bases_for(X,[]),lambda:m.bases_for(np.full((9,2),np.nan),[1]),
 lambda:m.bases_for(np.ones(9),[1]),lambda:m.bases_for(X,"2"),
 lambda:m.project((np.zeros(4),np.eye(4),np.zeros(4)),X),
 lambda:m.project((np.zeros(3),np.eye(4),np.ones(4)),X),
 lambda:m.project(bases[2],np.full((3,4),np.nan)),lambda:m.project("basis",X),
 lambda:m.fit_logistic(X,np.zeros(30,int),0.1),lambda:m.fit_logistic(X,y.astype(bool),0.1),
 lambda:m.fit_logistic(X,y,-1),lambda:m.fit_logistic(X,y,float("nan")),
 lambda:m.fit_logistic(np.full((30,4),np.nan),y,0.1),lambda:m.fit_logistic(X,y[:10],0.1),
 lambda:m.fit_logistic(X,np.where(y,2,0),0.1),lambda:ro.predict(np.full(4,np.nan)),
 lambda:ro.predict(np.ones(3)),lambda:ro.predict("x"))
print("ok")
