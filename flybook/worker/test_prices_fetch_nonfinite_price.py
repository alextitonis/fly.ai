import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import prices
prices._dexscreener=lambda addrs,timeout: {"ETH":float("inf"),"FLYAI":2.5,"PONS":float("nan"),"GIGA":"3"}
prices._gecko=lambda timeout,missing: {}
out=prices.fetch()
assert out.get("FLYAI")==2.5 and "ETH" not in out and "PONS" not in out and "GIGA" not in out, out
print("ok")
