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
stub("pkg.blink",BIT_S=0.1,CODE=(),PERIOD=1.0,BlinkReader=object,ForwardCamera=object,blink_on=object,paint_lamp=object)
import pkg.blink_eval as m
from types import SimpleNamespace as NS
assert len(m.layout(0))==8 and m.hit([NS(u=10.,v=10.)],11.,10.) and not m.hit([],0.,0.)
bad(lambda:m.layout(1.5),lambda:m.layout(True),lambda:m.layout("1"),lambda:m.hit([],float("nan"),0),
 lambda:m.hit([NS(u=float("nan"),v=0.)],0,0),lambda:m.hit([NS()],0,0),lambda:m.hit([],True,0))
print("ok")
