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
import gzip, json, tempfile
from pathlib import Path
d=Path(tempfile.mkdtemp()); f=d/"m.states.jsonl.gz"
with gzip.open(f,"wt") as fh: fh.write(json.dumps({"a":1})+"\n\n")
assert m.load(f)==[{"a":1}]
with gzip.open(f,"wt") as fh: fh.write("[1,2]\n")
bad(lambda:m.load(f),lambda:m.load(123),lambda:m.load(d/"missing.gz"),lambda:m.load(""))
with gzip.open(f,"wt") as fh: fh.write("not json\n")
bad(lambda:m.load(f))
def frame(cmd,you,opp=None):
    return {"cmd":cmd,"state":{"phase":"fight","you":you,"opp":opp or {"x":10}}}
frames=[frame({"punch":True},{"x":0,"actionable":True}),
        frame({},{"x":0,"attack":"punch","attackConnected":True})]
assert m.press_moments(frames)==[(0,10.0,1.0)]
bad(lambda:m.press_moments(frames,"jump"),lambda:m.press_moments(frames,""),
 lambda:m.press_moments("x"),lambda:m.press_moments([[]]),
 lambda:m.press_moments([frame({"punch":"yes"},{"x":0,"actionable":True})]+frames[1:]),
 lambda:m.press_moments([frame({"punch":True},{"x":0,"actionable":True},{"x":float("nan")})]+frames[1:]),
 lambda:m.press_moments([{"cmd":{}}]),lambda:m.press_moments([{"state":{}}]))
print("ok")
