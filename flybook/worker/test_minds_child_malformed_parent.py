import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import math, random, minds
bad={"fly_id":"a","inherit":"all","traits":"x","learned":"y","tubes":"z","memory":"abc"}
kid=minds.child("kid",bad,None,random.Random(0))
assert kid["parents"]==["a"] and kid["tubes"]=={} and kid["memory"]==[]
assert all(math.isfinite(v) for v in kid["traits"].values())
good=minds.born("b",random.Random(1),"all")
kid=minds.child("kid2",good,None,random.Random(2))
assert kid["parents"]==["b"] and set(kid["traits"])==set(minds.TRAITS)
print("ok")
