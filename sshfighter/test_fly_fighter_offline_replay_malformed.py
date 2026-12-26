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

import json, tempfile
from pathlib import Path
from types import SimpleNamespace
stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",Eyes=object,FeatureDetectors=object,blob_for=lambda *a:a)
stub("reservoir",EXPLORE_P={},MOVE_EXPLORE=0.5,MOVE_HOLD=10,Featurizer=object,Readout=object,Recorder=object)
import fly_fighter as m
fly=SimpleNamespace(react=lambda state:{"moveX":0},
    decoder=SimpleNamespace(snapshot=lambda:{"steer_L":0,"steer_R":0,"escape_L":0,"escape_R":0}),
    step_ms=1.0)
m.offline(fly,0.1)
bad(lambda:m.offline(fly,0),lambda:m.offline(fly,-1),lambda:m.offline(fly,float("nan")),
 lambda:m.offline(fly,True),lambda:m.offline(fly,"1"),lambda:m.offline(None,1),
 lambda:m.offline(fly,1,dash=object()))
d=Path(tempfile.mkdtemp()); f=d/"m1.jsonl"
f.write_text(json.dumps({"state":{"phase":"idle"}})+"\n")
m.replay(fly,str(f),speed=0)
bad(lambda:m.replay(fly,str(f),speed=-1),lambda:m.replay(fly,str(f),speed=float("nan")),
 lambda:m.replay(fly,str(f),speed=True),lambda:m.replay(fly,str(f),speed="1"),
 lambda:m.replay(fly,123),lambda:m.replay(fly,""),lambda:m.replay(fly,str(d/"missing.jsonl")),
 lambda:m.replay(None,str(f)),lambda:m.replay(fly,str(f),dash=object()))
print("ok")
