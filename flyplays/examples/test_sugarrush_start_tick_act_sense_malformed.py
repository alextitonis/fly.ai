import sys,types
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")

import importlib.util
class Game:
    def thing_at(self,right,ahead,size,kind=None,key=None): return (right,ahead,size,kind,key)
class State:
    def __init__(self,alive,score): self.alive,self.score=alive,score
class Decision:
    def __init__(self,left=False,right=False): self.left,self.right=left,right
stub("flyplays",Decision=Decision,Fly=object,Game=Game,State=State,play=lambda *a,**k:None)
import os; spec=importlib.util.spec_from_file_location("sugar",os.path.join(os.path.dirname(__file__),"03_my_first_game.py")); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
g=m.SugarRush(); g.start(1); assert g.tick(0.1).alive and g.sense()
g.act(Decision(right=True)); h=g.heading; assert h>0
bad(lambda:m.SugarRush().start(True),lambda:m.SugarRush().start(-1),lambda:m.SugarRush().start("1"),
 lambda:m.SugarRush().start(1.5),lambda:m.SugarRush().tick(0.1),lambda:g.tick(float("nan")),
 lambda:g.tick(-1),lambda:g.tick("0.1"),lambda:g.tick(True),
 lambda:g.act(Decision(left="yes")),lambda:g.act(object()),lambda:g.act(None))
g.x=float("nan"); bad(lambda:g.sense(),lambda:g.tick(0.1))
g.x=240.0; g.sugar=(float("inf"),10); bad(lambda:g.sense())
print("ok")
