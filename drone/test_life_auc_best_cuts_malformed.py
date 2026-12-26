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
stub("cv2")
import numpy as np, life as m
assert m.auc(np.array([0.9,0.1]),np.array([1,0]))==1.0
rows=[{"kind":"none","person":0.1,"animal":0.1},{"kind":"person","person":0.9,"animal":0.2}]
assert m.best_cuts(rows)==(0.15,0.15)
bad(lambda:m.auc(np.array([]),np.array([])),lambda:m.auc(np.array([np.nan,0.1]),np.array([1,0])),
 lambda:m.auc(np.array([0.9,0.1]),np.array([1,2])),lambda:m.auc(np.array([0.9]),np.array([1,0])),
 lambda:m.auc(np.array([0.9,0.8]),np.array([1,1])),lambda:m.best_cuts([],0.06),lambda:m.best_cuts(rows,1.5),
 lambda:m.best_cuts(rows,float("nan")),lambda:m.best_cuts([{"kind":"person","person":0.9,"animal":0.1}]),
 lambda:m.best_cuts([{"kind":"none","person":float("nan"),"animal":0.1}]))
print("ok")
