import os, sys, types, importlib.util
from dataclasses import dataclass
pkg=types.ModuleType("pkg"); pkg.__path__=[]; sys.modules["pkg"]=pkg
fly=types.ModuleType("pkg.fly")
@dataclass
class Thing:
    bearing: float; size: float=0.1; kind: str="creature"; key: object=None
fly.Thing=Thing; fly.Decision=object; sys.modules["pkg.fly"]=fly
spec=importlib.util.spec_from_file_location("pkg.game",os.path.join(os.path.dirname(__file__),"game.py")); game=importlib.util.module_from_spec(spec)
sys.modules["pkg.game"]=game; spec.loader.exec_module(game)
t=game.Game.thing_at(0,10,1); assert t.bearing==0 and t.size>0
tap=game.Tap(0.25); assert tap(True,0.01) is True and tap(True,0.01) is False
for fn in (lambda:game.Tap(-1),lambda:game.Tap(float("nan")),lambda:tap(True,-0.1),
           lambda:tap(True,float("inf")),lambda:game.Game.thing_at(float("nan"),10,1),
           lambda:game.Game.thing_at(0,10,-1),lambda:game.Game.thing_at(0,10,float("nan")),
           lambda:game.Game.thing_at(0,10,1,kind="")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
