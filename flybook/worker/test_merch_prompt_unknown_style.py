import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import sys, types
ch=types.ModuleType("chain"); ch.DECIMALS=18; sys.modules["chain"]=ch
me=types.ModuleType("memes"); me.color_name=lambda c: "red"; sys.modules["memes"]=me
import merch
merch.personality=lambda fly: "normie"
assert "sticker" in merch.prompt({"color":"#f00"},"sticker",None)
assert "sticker" in merch.prompt(None,"bogus",123)
merch.personality=lambda fly: "bogus"
assert "slice of fruit" in merch.prompt({},"retro",None)
print("ok")
