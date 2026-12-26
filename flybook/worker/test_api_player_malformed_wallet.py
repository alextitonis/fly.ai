import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import os, sys, types
os.environ.setdefault("SUPABASE_URL","https://example.invalid")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY","test")
for n in ("chain","memes","merch","minds"):
    sys.modules[n]=types.ModuleType(n)
s=types.ModuleType("settings"); s.FREE_FLIES=1; sys.modules["settings"]=s
d=types.ModuleType("duels"); d.KINDS=("quickdraw","stare"); sys.modules["duels"]=d
import api
api.handle_of=lambda user: None
w="0x"+"a"*40
assert api.player({"id":"u"},w)=="0xaaaa…aaaa"
for bad in (123,"short"):
    try:
        api.player({"id":"u"},bad); raise AssertionError(bad)
    except api.ApiError:
        pass
api.handle_of=lambda user: "han"
assert api.player({"id":"u"},123)=="han"
assert api.player({"id":"u"},w)=="han"
print("ok")
