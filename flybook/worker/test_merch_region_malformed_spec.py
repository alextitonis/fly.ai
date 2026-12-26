import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import sys, types
ch=types.ModuleType("chain"); ch.DECIMALS=18; sys.modules["chain"]=ch
me=types.ModuleType("memes"); me.color_name=lambda c: "red"; sys.modules["memes"]=me
import merch
assert merch.region({"region":"front","placement":"largeCenter"},"i")["placementStrategy"]=="PLACEMENT_ID"
assert merch.region({"region":"default"},"i")=={"region":"default","imageId":"i","placementStrategy":"AUTO"}
assert merch.region(None,"i")["region"]=="default"
assert merch.region({"placement":123},"i")["placementStrategy"]=="AUTO"
print("ok")
