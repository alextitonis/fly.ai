import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import sys, types
ch=types.ModuleType("chain"); ch.DECIMALS=18; sys.modules["chain"]=ch
me=types.ModuleType("memes"); me.color_name=lambda c: "red"; sys.modules["memes"]=me
import merch
merch.env=lambda name: "x"
class R:
    def __init__(self,code,headers=None):
        self.status_code=code; self.headers=headers or {}; self.ok=code<300; self.content=b"{}"; self.text=""
    def json(self): return {"ok":True}
for header,want in (("soon",15.0),("inf",15.0),("-5",0.0),("2",2.0)):
    seq=[R(429,{"Retry-After":header}),R(200)]; slept=[]
    merch.requests.request=lambda *a,**kw: seq.pop(0)
    merch.time.sleep=lambda s: slept.append(s)
    assert merch.fw("GET","x")=={"ok":True} and slept==[want],(header,slept)
print("ok")
