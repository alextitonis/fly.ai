import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import sys, types
req=types.ModuleType("requests"); req.RequestException=Exception; req.HTTPError=Exception
sys.modules["requests"]=req
ea=types.ModuleType("eth_account"); ea.Account=object; sys.modules["eth_account"]=ea
eu=types.ModuleType("eth_utils"); eu.keccak=lambda text=None: b"\x00"*32; sys.modules["eth_utils"]=eu
import flyai_keeper as k
class R:
    def __init__(self,v): self.v=v
    def json(self): return self.v
good={"baseToken":{"address":k.FLYAI},"priceUsd":"2.5","liquidity":{"usd":10}}
bad=[None,"x",{"baseToken":{"address":k.FLYAI},"priceUsd":"inf","liquidity":{"usd":999}},
     {"baseToken":{"address":k.FLYAI},"priceUsd":"abc","liquidity":{"usd":"lots"}},good]
k.requests.get=lambda url,timeout=None: R(bad)
assert k.dexscreener()==2.5
k.requests.get=lambda url,timeout=None: R({"pairs":[]})
assert k.dexscreener() is None
print("ok")
