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

import json, tempfile, os
from pathlib import Path
import numpy as np
class FakeReadout:
    cv_score=0.5; components=5; lam=1.0
    @classmethod
    def fit(cls,features,y,**kw): return cls()
    @classmethod
    def load(cls,path): return cls()
    def save(self,path): pass
stub("flybrain"); stub("flybrain.reservoir",Readout=FakeReadout)
def speak(brain,trials,seed=7,tag=""):
    return {"songs":np.ones((4,8),np.float32),"labels":np.array([0,1,0,1])}
stub("flytalk",BIN_S=0.1,CONTEXTS={"a":[],"b":[]},NAMES=["a","b"],
     sound_of=lambda songs,rest: songs,speak=speak,windows=lambda dt:(4,4))
import decode as m
class Brain: dt=0.05
brain=Brain()
readout,rest=m.calibrate(brain,trials=2,seed=1)
assert rest==2.0 and readout.cv_score==0.5
bad(lambda:m.calibrate(brain,trials=True),lambda:m.calibrate(brain,trials=1.5),
 lambda:m.calibrate(brain,trials="2"),lambda:m.calibrate(brain,trials=0),
 lambda:m.calibrate(brain,seed=-1),lambda:m.calibrate(brain,seed="x"),
 lambda:m.calibrate(type("B",(),{"dt":float("nan")})()),
 lambda:m.calibrate(type("B",(),{"dt":"0.05"})()),lambda:m.calibrate(None),
 lambda:m.calibrate_cached(brain,cache="yes"),lambda:m.calibrate_cached(brain,force=1),
 lambda:m.calibrate_cached(brain,trials=0))
d=tempfile.mkdtemp(); meta=Path(d)/"readout.json"; npz=Path(d)/"readout.npz"; npz.write_bytes(b"x")
m.META_PATH,m.READOUT_PATH=meta,npz
fp=json.loads(json.dumps(m.fingerprint(brain.dt,8,7)))
for rest_v,cv in [(float("inf"),0.5),(-1.0,0.5),(True,0.5),(0.1,"bad"),(0.1,float("nan"))]:
    meta.write_text(json.dumps({"fingerprint":fp,"rest":rest_v,"cv_score":cv}))
    bad(lambda:m.calibrate_cached(brain))
meta.write_text(json.dumps({"fingerprint":fp,"rest":0.25,"cv_score":0.5}))
r,rest=m.calibrate_cached(brain); assert rest==0.25
print("ok")
