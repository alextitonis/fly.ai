import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m;return m
stub("sklearn");stub("sklearn.linear_model",LogisticRegression=object)
stub("sklearn.pipeline",make_pipeline=lambda *a:None);stub("sklearn.preprocessing",StandardScaler=object)
stub("gestures",FRAMES=4,dn_features=lambda c:c.astype(float))
import readout_checks as r
assert r.x_of(np.ones((2,4)),2).shape==(2,2)
for fn in (lambda:r.x_of(np.ones((2,4)),-1),lambda:r.x_of(np.ones((2,4)),0),
 lambda:r.x_of(np.ones((2,4)),99),lambda:r.x_of(np.ones(4)),
 lambda:r.x_of(np.array([[float("nan")]])),lambda:r.same_neurons([1],[1],[1],[1],k=0),
 lambda:r.same_neurons([1],[1],[1],[1],k=1.5),lambda:r.same_neurons([1],[1],[1],[1],k=True)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
