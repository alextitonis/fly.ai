import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m
stub("episode",Episodes=object);stub("settings",clean=lambda s:dict(s))
import actions
r=object.__new__(actions.ActionReader)
r.masks={a["key"]:np.array([1,0,0],bool) for a in actions.ACTIONS}
assert actions.profile_key({"a":1})=='{"a": 1}'
assert r.values(np.ones((2,3)),np.array([1.,2])).shape==(2,6)
nan=float("nan")
for fn in (lambda:actions.profile_key("x"),lambda:r.values(np.array([[nan,0,0]]),np.array([1.])),
 lambda:r.values(-np.ones((1,3)),np.array([1.])),lambda:r.values(np.ones(3),np.array([1.])),
 lambda:r.values(np.ones((2,3)),np.array([1.])),lambda:r.values(np.ones((1,3)),np.array([nan]))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
