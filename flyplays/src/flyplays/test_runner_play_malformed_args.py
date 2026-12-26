import os, sys, types, importlib.util
from dataclasses import dataclass, field
pkg=types.ModuleType("pkg"); pkg.__path__=[]; sys.modules["pkg"]=pkg
flym=types.ModuleType("pkg.fly"); flym.Fly=object; sys.modules["pkg.fly"]=flym
@dataclass
class State:
    alive: bool=True; score: float=0.0
g=types.ModuleType("pkg.game"); g.Game=object; g.State=State; sys.modules["pkg.game"]=g
spec=importlib.util.spec_from_file_location("pkg.runner",os.path.join(os.path.dirname(__file__),"runner.py"))
runner=importlib.util.module_from_spec(spec); sys.modules["pkg.runner"]=runner; spec.loader.exec_module(runner)
class Fly:
    p={}; dt=0.02
    def configure(self,**k): pass
    def reset(self,seed): pass
class Game:
    name="g"; settings={}; dt=None; score_name="score"
    def start(self,seed): pass
    def close(self): pass
assert runner.play(Game(),Fly(),seed=1,seconds=0).seconds==0
for kw in ({"seconds":-1},{"seconds":float("nan")},{"seed":True},{"seed":1.5},
           {"until":float("nan")},{"settings":[]},{"clip":123},{"quiet":"yes"}):
    try: runner.play(Game(),Fly(),**kw); raise AssertionError(kw)
    except ValueError: pass
print("ok")
