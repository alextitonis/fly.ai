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
stub("sim",CRUISE=1.0,DroneSim=object,Thing=lambda *a:a)
stub("sim.world",BEACONS={},LEADER_RADIUS=0.08,LEADER_RANGE=3.5,PILLAR_RADIUS=0.12,Leader=object,
 _segment_gap=lambda a,b,q: float(np.hypot(*(np.asarray(q,float)-np.asarray(a,float)))))
stub("eyes",PixelEyes=object); stub("brainview",BrainView=object); stub("pilot",CAP=0.8,LOOM_GAIN=1,THREAT_NEAR=1,Pilot=object,Senses=object)
stub("flybrain",FlyBrain=object)
import numpy as np, follow as m
from types import SimpleNamespace as NS
sim=NS(pos=np.array([0.,0.,1.]),heading=0.0,pillars=[])
out=m.seen_decoy(sim,NS(pos=np.array([1.,0.,1.]))); assert out[0]=="leader" and out[2]==1.0
bad(lambda:m.seen_decoy(NS(pos=np.array([np.nan,0.,1.]),heading=0.,pillars=[]),NS(pos=np.ones(3))),
 lambda:m.seen_decoy(sim,NS(pos=np.array([1.,np.inf,1.]))),
 lambda:m.seen_decoy(NS(pos=np.zeros(3),heading=float("nan"),pillars=[]),NS(pos=np.ones(3))),
 lambda:m.seen_decoy(NS(pos=np.zeros(3),heading=0.,pillars=[(np.nan,0.)]),NS(pos=np.ones(3))))
print("ok")
