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
import os
pkg=stub("pkg"); pkg.__path__=[os.path.dirname(os.path.abspath(__file__))]
stub("pkg.beacon",Beacon=object,Sighting=object)
import numpy as np, pkg.blink as m
assert isinstance(m.blink_on(0.0),bool)
cam=m.ForwardCamera()
b,d=m.pixel_to_angles(cam.cx,cam.cy,cam); assert abs(b)<0.2
assert m.angles_to_pixel(b,d,cam) is not None
bad(lambda:m.blink_on(float("nan")),lambda:m.blink_on(0,rate=0),lambda:m.blink_on(0,rate=-1),lambda:m.blink_on(True),
 lambda:m.pixel_to_angles(float("nan"),0,cam),lambda:m.pixel_to_angles(0,float("inf"),cam),
 lambda:m.angles_to_pixel(float("nan"),0,cam),lambda:m.angles_to_pixel(0,True,cam))
print("ok")
