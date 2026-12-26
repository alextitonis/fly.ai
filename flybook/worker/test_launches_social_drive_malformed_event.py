import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import launches
bonds={launches.pair("me","pal"):"friends"}
events=[None,"x",{"symbol":"ABC"},{"fly_id":[],"symbol":"ABC","kind":"shill"},
        {"fly_id":"pal","symbol":"ABC","kind":"shill"}]
out=launches.social_drive("me",events,bonds,{"ABC"})
assert out["target"]=={"ABC":1.0}, out
assert launches.social_drive("me",events,bonds,"ABC")["target"]=={}
assert launches.social_drive("me",None,None,{"ABC"})["target"]=={}
print("ok")
