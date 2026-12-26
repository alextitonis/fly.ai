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

import numpy as np, json
stub("episode",Episodes=object); stub("settings",clean=lambda s:s or {})
import actions as m
r=m.ActionReader.__new__(m.ActionReader); r.own={}; r.mean=r.sd=None
r.masks={a["key"]:np.array([True,False,False,False]) for a in m.ACTIONS}
r.left=np.array([False,True,False,False]); r.right=np.array([False,False,True,False])
class Eps:
    max_batch=2
    def run(self,kinds,seed=0,settings=None):
        n=len(kinds); return np.ones((n,4)),np.ones(n)
r.eps=Eps()
assert r.fit_values(np.ones((3,6)))["jumped"]["mean"]==1.0
key=json.dumps({"senses":{}})
r.fit_profiles([key],seed=1,samples=2); assert key in r.own
assert r.export_profiles()[key]["mean"]
bad(lambda:r.fit_values(np.full((2,6),float("nan"))),lambda:r.fit_values(-np.ones((2,6))),
 lambda:r.fit_values(np.ones((2,5))),lambda:r.fit_values(np.ones((0,6))),lambda:r.fit_values(np.ones(6)),
 lambda:r.fit_values(np.array([[True]*6])),lambda:r.fit_values("rows"),
 lambda:r.fit_profiles(key,seed=1),lambda:r.fit_profiles([key,key],seed=1),
 lambda:r.fit_profiles(["not json"],seed=1),lambda:r.fit_profiles([key],seed=-1),
 lambda:r.fit_profiles([key],seed=1,samples=True),lambda:r.fit_profiles([key],seed=1,samples=0))
for own in [{key:(np.full(8,float("nan")),np.ones(8))},{key:(np.ones(7),np.ones(7))},
            {key:(np.ones(8),np.zeros(8))},{key:np.ones(8)},"nope"]:
    r.own=own; bad(lambda:r.export_profiles())
print("ok")
