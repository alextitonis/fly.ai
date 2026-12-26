import sys, types, os, importlib.util
from collections import namedtuple
D=os.path.dirname(os.path.abspath(__file__))
pkg=types.ModuleType("pkg"); pkg.__path__=[D]; sys.modules["pkg"]=pkg
games=types.ModuleType("pkg.games"); games.__path__=[D]; sys.modules["pkg.games"]=games
fly=types.ModuleType("pkg.fly"); fly.Decision=object; sys.modules["pkg.fly"]=fly
game=types.ModuleType("pkg.game"); game.State=namedtuple("State",["alive","score"])
class Tap:
    def __init__(self,*a): pass
    def __call__(self,*a): return False
class Game:
    def thing_at(self,*a,**k): return None
game.Game,game.Tap=Game,Tap; sys.modules["pkg.game"]=game
spec=importlib.util.spec_from_file_location("pkg.games.fruit",os.path.join(D,"fruit.py"))
m=importlib.util.module_from_spec(spec); sys.modules["pkg.games.fruit"]=m; spec.loader.exec_module(m)
g=m.FruitFall(); g.start(1); st=g.tick(0.02); assert st.alive and g.t>0
for dt in (-0.02,float("nan"),float("inf"),True):
    try:
        g.tick(dt); raise AssertionError(dt)
    except ValueError: pass
print("ok")
