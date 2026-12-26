import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import launches
def boom(*a): raise RuntimeError("no model")
launches.generate=boom; launches.badge=lambda color,symbol: b"badge"
saved={}
out=launches.make_image(lambda p,d: saved.update({p:d}), None, None, "normie")
assert out["image_path"].startswith("fly-") and list(saved.values())==[b"badge"], out
out=launches.make_image(lambda p,d: saved.update({p:d}), {"color":"#123456"}, "ABC", "normie")
assert out["image_path"].startswith("abc-"), out
print("ok")
