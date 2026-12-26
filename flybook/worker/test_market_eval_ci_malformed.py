import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m
stub("market");stub("minds");stub("actions",ActionReader=object)
stub("episode",Episodes=object);stub("settings",clean=lambda s:s)
import market_eval as me
lo,mid,hi=me.ci(np.array([1.,2,3]),np.random.default_rng(0),100);assert lo==2.0
for fn in (lambda:me.ci(np.array([float("nan"),1]),np.random.default_rng(0),100),
 lambda:me.ci(np.ones((2,2)),np.random.default_rng(0),100),
 lambda:me.ci(np.array([1.,2]),np.random.default_rng(0),0),
 lambda:me.ci(np.array([1.,2]),np.random.default_rng(0),-5),
 lambda:me.ci(np.array([1.,2]),None,100)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
