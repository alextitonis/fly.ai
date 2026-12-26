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
stub("flybrain"); stub("flybrain.reservoir",Trace=object,auc=object,bases_for=object,fit_logistic=object,fit_ridge=object,project=object)
import numpy as np, reservoir as m
assert m.distance_features(np.array([0.,5.])).shape==(2,3)
assert m.best_threshold(np.array([1,0]),np.array([0.9,0.1]))==0.9
assert "n=2" in m.fmt(np.array([1.,3.])) and m.fmt(np.array([])).strip()=="n/a"
bad(lambda:m.distance_features(np.array([-5.])),lambda:m.distance_features(np.array([np.nan])),
 lambda:m.distance_features(np.array([])),lambda:m.distance_features(np.ones((2,2))),
 lambda:m.best_threshold(np.array([1,0]),np.array([np.nan,0.1])),lambda:m.best_threshold(np.array([1]),np.array([0.9,0.1])),
 lambda:m.best_threshold(np.array([1,0]),np.array([0.9,0.1]),beta=0),lambda:m.best_threshold(np.array([2,0]),np.array([0.9,0.1])),
 lambda:m.fmt(np.array([1.])),lambda:m.fmt(np.array([1.,np.nan])))
print("ok")
