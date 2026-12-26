import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m;return m
stub("cv2");stub("joblib");stub("torch");stub("sklearn")
stub("sklearn.linear_model",LogisticRegression=object);stub("sklearn.pipeline",make_pipeline=lambda *a:None)
stub("sklearn.preprocessing",StandardScaler=object);stub("torchvision")
stub("torchvision.models",MobileNet_V3_Small_Weights=object,mobilenet_v3_small=lambda *a,**k:None)
import smoke
assert smoke.below_horizon(np.zeros((6,4,3))).shape==(4,4,3)
for fn in (lambda:smoke.below_horizon(np.zeros((6,4))),lambda:smoke.below_horizon(np.zeros((0,4,3))),
 lambda:smoke.below_horizon(np.zeros((6,4,1))),lambda:smoke.below_horizon(np.full((6,4,3),float("nan"))),
 lambda:smoke.below_horizon([[[0,0,0]]])):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
