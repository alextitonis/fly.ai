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
stub("fly_fighter",JUMP_NEAR=60.0,detector_inputs=lambda st:(None,[],0.0),
     what_the_fly_sees=lambda st:[])
stub("reservoir",COMPONENTS=(5,20,60),HORIZON=15,LAMBDAS=(0.1,),bases_for=lambda X,ks:{k:None for k in ks},
     cv_attack=lambda *a:{},fit_logistic=lambda X,y,lam:(np.zeros(X.shape[1]),0.0),
     fmt=lambda v:"x",folds=lambda pm:[],pick=lambda r:max(r),project=lambda b,X:X)
stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",ENCODER={},Eyes=object,FeatureDetectors=object)
import replay as m
import tempfile
from pathlib import Path
d=Path(tempfile.mkdtemp())
bad_exit(lambda:m.replay_folder(str(d),{"a":[1.0,2.0]},"enc-v1"))  # valid args: no recordings
bad(lambda:m.replay_folder(str(d),{"a":[1.0]},"../escape"),
 lambda:m.replay_folder(str(d),{"a":[1.0]},"a/b"),
 lambda:m.replay_folder(str(d),{},"k"),lambda:m.replay_folder(str(d),{"a":[]},"k"),
 lambda:m.replay_folder(str(d),{"a":[float("nan")]},"k"),
 lambda:m.replay_folder(str(d),{"a":[1.0],"b":[1.0,2.0]},"k"),
 lambda:m.replay_folder(str(d),{"a":[True]},"k"),
 lambda:m.replay_folder(str(d),{"a":[1.0]},"k",average="yes"),
 lambda:m.replay_folder("",{"a":[1.0]},"k"),
 lambda:m.replay_folder(str(d/"missing"),{"a":[1.0]},"k"),
 lambda:m.replay_folder(123,{"a":[1.0]},"k"))
print("ok")
