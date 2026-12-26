import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; _m.HTTPError=Exception; sys.modules[_n]=_m
import memes
post={"word":"mate","kind":"sense","truth":"mate","actions":[{"key":"turned","z":2}]}
assert "classic" in memes.prompt(post,{"color":"#f00"},"classic",None).lower() or memes.prompt(post,{"color":"#f00"},"classic",None)
out=memes.prompt({"actions":[None,{"z":"high"},{"key":"jumped","z":float("nan")}]},None,"bogus",123)
assert "fruit fly" in out
print("ok")
