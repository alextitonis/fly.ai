import sys,types
m=types.ModuleType("play")
for n in ("add_common","make_brain","open_browser","play","seeds","settings"): setattr(m,n,lambda *a,**k:None)
sys.modules["play"]=m
import sweep as s
nan=float("nan")
assert s.summary([{"pipes":2,"seconds":10,"flaps":5},{"pipes":0,"seconds":10,"flaps":5}])["mean_pipes"]==1.0
for fn in (lambda:s.summary([{"pipes":nan,"seconds":10,"flaps":1}]),lambda:s.summary([]),
 lambda:s.summary("x"),lambda:s.summary([{"pipes":-1,"seconds":10,"flaps":1}]),
 lambda:s.summary([{"pipes":1,"seconds":0,"flaps":1}]),lambda:s.summary([{"pipes":1,"seconds":nan,"flaps":1}]),
 lambda:s.summary([{"pipes":1,"seconds":10,"flaps":-1}]),lambda:s.summary([{"pipes":1.5,"seconds":10,"flaps":1}])):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
