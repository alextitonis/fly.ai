import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import sys, types
ch=types.ModuleType("chain"); ch.DECIMALS=18; sys.modules["chain"]=ch
me=types.ModuleType("memes"); me.color_name=lambda c: "red"; sys.modules["memes"]=me
import merch
merch.db=lambda *a,**kw: [None,{"design_id":1,"margin":5},
 {"fourthwall_id":"a","design_id":2,"margin":float("inf"),"merch_designs":{"user_id":"u"}},
 {"fourthwall_id":"b","design_id":3,"margin":True},
 {"fourthwall_id":"c","design_id":4,"margin":7.5,"merch_designs":{"user_id":"v"}}]
assert merch.products_map()=={"c":{"design_id":4,"margin":7.5,"owner":"v"}}
print("ok")
