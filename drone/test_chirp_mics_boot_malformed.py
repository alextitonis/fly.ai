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
stub("flybrain",FlyBrain=object); stub("flytalk",rewire=lambda *a:None)
stub("hear",STOP_SPIKES=4,ear=object,rolling=object); stub("pilot",CAP=0.8,ESCAPE_SPIKES=4,ESCAPE_WINDOW=10,GROUPS={},WINDOW=10,Pilot=object)
stub("sim",ARENA=5.0,DroneSim=object)
import numpy as np, chirp as c
l,r=c.mics(0.0,1.0); assert abs(l-0.5)<1e-9 and abs(r-0.5)<1e-9
assert c.boot(np.array([1.,2.]),np.array([0.,1.]),reps=50)[0]==1.0
bad(lambda:c.mics(float("nan"),1),lambda:c.mics(0,-1),lambda:c.mics(True,1),lambda:c.mics(0,float("inf")),
 lambda:c.boot(np.array([]),np.array([1.])),lambda:c.boot(np.array([np.nan]),np.array([1.])),
 lambda:c.boot(np.ones((2,2)),np.ones(2)),lambda:c.boot(np.ones(2),np.ones(2),reps=0),lambda:c.boot(np.ones(2),np.ones(2),reps=True))
print("ok")
