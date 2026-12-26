import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import autopilot
w="0x"+"a"*40
out=autopilot.owners([None,"x",{"owner":123,"settings":{"missions":True}},
 {"owner":w,"settings":"missions"},{"owner":w,"settings":{"flybook":"x"}},
 {"owner":w,"settings":{"flybook":{"duels":True}}}])
assert list(out)==[w] and out[w].duels and not out[w].missions
assert autopilot.owners(None)=={}
print("ok")
