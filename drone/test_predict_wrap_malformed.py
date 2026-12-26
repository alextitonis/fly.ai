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
stub("PIL",Image=object,ImageDraw=object,ImageFont=object)
stub("eyes",PixelEyes=object); stub("events",Events=object); stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",FeatureDetectors=object); stub("flytalk",rewire=lambda *a:None)
stub("follow",TURN_GAIN=0.1,FollowPilot=object,FollowSenses=object); stub("pilot",Pilot=object)
stub("sim",DroneSim=object,Thing=object); stub("sim.world",BEACONS=[])
import numpy as np, predict as p
assert abs(p.wrap(0.5)-0.5)<1e-12 and abs(p.wrap(4.0)-(4.0-2*np.pi))<1e-12
bad(lambda:p.wrap(float("nan")),lambda:p.wrap(float("inf")),lambda:p.wrap(True),lambda:p.wrap(np.array([0.1,0.2])),lambda:p.wrap("1"))
print("ok")
