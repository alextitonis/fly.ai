import numpy as np, patrol
r=patrol.Lawnmower(0,0,20,20,5.0); assert r.goal() is not None and 0 <= r.progress < 1
for args in [(0,0,20,20,0),(0,0,20,20,-5),(0,0,20,20,float("nan")),(0,0,0,20,5),(0,0,20,float("inf"),5)]:
    try:
        patrol.Lawnmower(*args); raise AssertionError(args)
    except ValueError: pass
try:
    patrol.Lawnmower(0,0,20,20,5.0,step=0); raise AssertionError("step")
except ValueError: pass
for here,reach in [(np.array([float("nan"),0.0]),1.0),(np.zeros(2),float("nan")),(np.zeros(2),-1.0)]:
    try:
        r.advance(here,reach); raise AssertionError((here,reach))
    except ValueError: pass
print("ok")
