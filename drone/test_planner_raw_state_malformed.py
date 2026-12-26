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
stub("sim",DroneSim=object)
import numpy as np, planner as m
from types import SimpleNamespace as NS
sim=NS(things=lambda fov=None:[NS(kind="fruit",bearing=0.0,distance=3.0)],pos=np.array([0.,0.,1.]),heading=0.0)
out=m.raw_state(sim); assert out.shape==(16,) and np.isfinite(out).all()
bad(lambda:m.raw_state(NS(things=lambda fov=None:[NS(kind="fruit",bearing=float("nan"),distance=1.)],pos=np.zeros(3),heading=0.)),
 lambda:m.raw_state(NS(things=lambda fov=None:[NS(kind="fruit",bearing=0.,distance=-1.)],pos=np.zeros(3),heading=0.)),
 lambda:m.raw_state(NS(things=lambda fov=None:[NS(kind="rock",bearing=0.,distance=1.)],pos=np.zeros(3),heading=0.)),
 lambda:m.raw_state(NS(things=lambda fov=None:[],pos=np.array([np.nan,0.]),heading=0.)),
 lambda:m.raw_state(NS(things=lambda fov=None:[],pos=np.zeros(3),heading=float("inf"))))
print("ok")
