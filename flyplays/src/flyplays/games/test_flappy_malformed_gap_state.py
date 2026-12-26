import os, sys, types, importlib.util
from dataclasses import dataclass
for n in ("pkg","pkg.games"):
    m=types.ModuleType(n); m.__path__=[]; sys.modules[n]=m
fly=types.ModuleType("pkg.fly")
@dataclass
class Thing:
    bearing: float; size: float=0.1; kind: str="creature"; key: object=None
fly.Thing=Thing; fly.Decision=object; sys.modules["pkg.fly"]=fly
g=types.ModuleType("pkg.game"); g.Tap=object; sys.modules["pkg.game"]=g
w=types.ModuleType("pkg.games.web"); w.WebGame=object; sys.modules["pkg.games.web"]=w
spec=importlib.util.spec_from_file_location("pkg.games.flappy",os.path.join(os.path.dirname(__file__),"flappy.py"))
fl=importlib.util.module_from_spec(spec); sys.modules["pkg.games.flappy"]=fl; spec.loader.exec_module(fl)
f=fl.Flappy(gap=120); f.state={"by":300.0,"gy":200.0,"gdx":150.0}
assert f.sense()[0].kind=="target"
for fn in (lambda:fl.Flappy(gap=-5),lambda:fl.Flappy(gap=1.5),lambda:fl.Flappy(easy="yes")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
for st in ({"by":float("nan"),"gy":1,"gdx":1},{"by":1},{"by":1,"gy":2,"gdx":float("inf")},None):
    f.state=st
    try: f.sense(); raise AssertionError(st)
    except ValueError: pass
print("ok")
