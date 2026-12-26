import sys, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _n in ("requests",):
    if _n not in sys.modules:
        _m=types.ModuleType(_n); _m.Session=object; _m.RequestException=Exception; sys.modules[_n]=_m
import math, launches
def run(dop, did={"buzzed"}):
    mind={"traits":{"risk":0.25},"launch":{"urge":0.0,"coins":[],"rounds":0,"last_round":None}}
    launches.grow_urge({}, mind, did, dop); return mind["launch"]["urge"]
assert math.isfinite(run(float("nan"))) and run(float("nan")) < 0.5
assert run(float("inf")) < 0.5
assert run(0.0, did="buzzedup") < run(0.0, did={"buzzed"})
assert run(1.0) > run(0.0)
print("ok")
