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
stub("mujoco"); stub("eyes",PixelEyes=object); stub("events",Events=object)
stub("flybrain",FlyBrain=object); stub("flybrain.eyes",FeatureDetectors=object)
stub("flytalk",rewire=lambda *a:None); stub("follow",TURN_GAIN=0.1,FollowPilot=object,FollowSenses=object)
stub("pilot"); stub("predict",Tracker=object)
stub("sim",ARENA=5.0,CRUISE=1.0,DroneSim=object,Thing=object); stub("sim.world",BEACONS=[],PILLAR_RADIUS=0.2)
import avoid as m
assert len(m.scatter_pillars(1,n=3))==3 and m.scatter_pillars(1,n=0)==[]
bad(lambda:m.scatter_pillars(1,n=-1),lambda:m.scatter_pillars(-1),lambda:m.scatter_pillars(True),
 lambda:m.scatter_pillars(1,gap=float("nan")),lambda:m.scatter_pillars(1,gap=-1),lambda:m.scatter_pillars(1.5))
print("ok")
