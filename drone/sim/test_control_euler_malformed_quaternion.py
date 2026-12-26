import numpy as np, control
assert control.euler([1,0,0,0])==(0.0,0.0,0.0)
assert abs(control.euler([2,0,0,0])[0])<1e-12
for q in [(0,0,0,0),(float("nan"),0,0,0),(1,0,0),(1,0,0,0,0),(float("inf"),0,0,0)]:
    try:
        control.euler(q); raise AssertionError(q)
    except ValueError: pass
c=object.__new__(control.Controller); c.reset(1.5); assert c.z_target==1.5
for h in (float("nan"),float("inf")):
    try:
        c.reset(h); raise AssertionError(h)
    except ValueError: pass
print("ok")
