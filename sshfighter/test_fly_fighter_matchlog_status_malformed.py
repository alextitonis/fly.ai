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

import tempfile
from pathlib import Path
from types import SimpleNamespace
stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",Eyes=object,FeatureDetectors=object,blob_for=lambda *a:a)
stub("reservoir",EXPLORE_P={},MOVE_EXPLORE=0.5,MOVE_HOLD=10,Featurizer=object,Readout=object,Recorder=object)
import fly_fighter as m
m.LOGS=Path(tempfile.mkdtemp())
log=m.MatchLog("match1")
fly=SimpleNamespace(decoder=SimpleNamespace(snapshot=lambda:{"steer_L":1.0,"steer_R":2.0,
    "escape_L":0.0,"escape_R":0.0}),step_ms=1.5)
st={"round":1,"you":{"x":0,"y":0,"hp":90},"opp":{"x":10,"y":0,"hp":80}}
log.write(st,{"moveX":1},fly); log.close()
assert list(m.LOGS.glob("*-match1.jsonl"))
m.print_status(st,{"moveX":1},fly); print()
bad(lambda:m.MatchLog("../evil"),lambda:m.MatchLog("a/b"),lambda:m.MatchLog(""),
 lambda:m.MatchLog(123),lambda:m.MatchLog(".."),
 lambda:m.print_status(st,{"moveX":True},fly),lambda:m.print_status(st,{"moveX":2},fly),
 lambda:m.print_status({**st,"you":{"x":0,"hp":float("nan")}}, {"moveX":0},fly),
 lambda:m.print_status({**st,"opp":{"x":"10","hp":80}},{"moveX":0},fly),
 lambda:m.print_status([],{"moveX":0},fly),lambda:m.print_status(st,[],fly),
 lambda:m.print_status(st,{"moveX":0},SimpleNamespace(
    decoder=SimpleNamespace(snapshot=lambda:{"steer_L":float("nan")}),step_ms=1.0)),
 lambda:m.print_status(st,{"moveX":0},SimpleNamespace(
    decoder=SimpleNamespace(snapshot=lambda:{"steer_L":0,"steer_R":0,"escape_L":0,"escape_R":0}),
    step_ms=float("inf"))))
log2=m.MatchLog("m2")
bad(lambda:log2.write([],{},fly),lambda:log2.write(st,[],fly))
log2.close()
print("ok")
