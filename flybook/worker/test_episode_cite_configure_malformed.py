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
import numpy as np
stub("fastbrain",FastBrain=object); stub("flybrain",FlyBrain=object); stub("flytalk",WING_MN=[])
stub("settings",DIAL_LEVELS={"normal":0.0},DIALS=[],SENSE_OF={"threat":"eyes"},clean=lambda s:s or {})
import episode as m
e=m.Episodes.__new__(m.Episodes)
e.type_matrix=np.eye(3); e.types=np.array(["a","b","c"]); e.cells={"threat":np.array([0])}
e.dial_cells={}; e.base=(1.0,1.0,1.0)
class B: pass
e.brain=B()
assert list(e.type_counts(np.array([1.,2,3])))==[1.,2,3]
assert e.cite(np.array([10.,0,0]),np.zeros(3),np.ones(3),top=2,min_z=2)==[{"type":"a","z":10.0}]
tuned=[{"temperament":{},"senses":{},"dials":{}}]
inj,dials=e.configure(tuned,[("threat",1.0)]); assert len(inj)==1
bad(lambda:e.type_counts(np.array([float("nan"),0,0])),lambda:e.type_counts(np.array([-1.,0,0])),
 lambda:e.type_counts(np.zeros(2)),lambda:e.cite(np.array([10.,0,0]),np.zeros(3),np.ones(3),top=-1),
 lambda:e.cite(np.array([10.,0,0]),np.zeros(3),np.ones(3),top=0),
 lambda:e.cite(np.array([10.,0,0]),np.zeros(3),np.ones(3),min_z=float("nan")),
 lambda:e.cite(np.array([10.,0,0]),np.zeros(2),np.ones(3)),
 lambda:e.configure(tuned,[("threat",1.0),("threat",1.0)]),
 lambda:e.configure(tuned,[("threat",float("nan"))]),lambda:e.configure(tuned,[("threat",2.0)]),
 lambda:e.configure(tuned,[("bogus",1.0)]),lambda:e.configure("abc",[("threat",1.0)]))
print("ok")
