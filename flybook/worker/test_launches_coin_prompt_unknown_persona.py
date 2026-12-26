import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import sys, types, launches
m=types.ModuleType("memes"); m.color_name=lambda c: "red"; sys.modules["memes"]=m
assert "rocket" in launches.coin_prompt({"color":"#f00"},"degen")
assert "slice of fruit" in launches.coin_prompt({"color":"#f00"},"bogus")
assert "slice of fruit" in launches.coin_prompt(None,None)
print("ok")
