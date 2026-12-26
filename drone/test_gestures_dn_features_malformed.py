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
stub("cv2"); stub("flybrain",FlyBrain=object); stub("flybrain.data",DATA=".")
import numpy as np, gestures as m
out=m.dn_features(np.ones((3,10))); assert out.shape[0]==3 and np.isfinite(out).all()
bad(lambda:m.dn_features(np.ones((3,4))),lambda:m.dn_features(np.ones(10)),
 lambda:m.dn_features(np.full((3,10),np.nan)),lambda:m.dn_features(-np.ones((3,10))),
 lambda:m.dn_features(np.zeros((0,10))))
print("ok")
