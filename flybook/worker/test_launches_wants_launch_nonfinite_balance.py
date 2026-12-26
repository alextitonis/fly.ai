import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import launches
class R:
    def random(self): return 0.0
def mind(): return {"launch":{"urge":2.0,"coins":[],"rounds":20,"last_round":None}}
assert launches.wants_launch(mind(), {"eth":1.0}, R()) is True
assert launches.wants_launch(mind(), {"eth":float("nan")}, R()) is False
assert launches.wants_launch(mind(), {"eth":float("inf")}, R()) is False
assert launches.wants_launch(mind(), {"eth":"1"}, R()) is False
assert launches.wants_launch(mind(), None, R()) is False
print("ok")
