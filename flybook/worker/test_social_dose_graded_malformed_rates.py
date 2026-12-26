import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import sys, types
for n in ("numpy","market"):
    sys.modules[n]=types.ModuleType(n)
la=types.ModuleType("launches"); la.STRANGER=0.15; la.TRUST={"friends":1.0}; sys.modules["launches"]=la
ac=types.ModuleType("actions"); ac.ActionReader=object; sys.modules["actions"]=ac
ep=types.ModuleType("episode"); ep.Episodes=object; sys.modules["episode"]=ep
se=types.ModuleType("settings"); se.clean=lambda x: x; sys.modules["settings"]=se
import social_dose_check as s
assert s.graded({"stranger":0.1,"friend":0.5,"two friends":0.9}) is True
assert s.graded({"stranger":0.1,"friend":0.5}) is False
assert s.graded(None) is False
assert s.graded({"stranger":"0.1","friend":0.5,"two friends":0.9}) is False
assert s.graded({"stranger":float("nan"),"friend":0.5,"two friends":0.9}) is False
print("ok")
