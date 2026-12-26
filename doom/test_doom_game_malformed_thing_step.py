import sys,types
vzd=types.ModuleType("vizdoom");vzd.__file__="/tmp/vizdoom/__init__.py";sys.modules["vizdoom"]=vzd
import game as g
assert g.Thing("Demon",0.1,0.2,1,False,True).name=="Demon"
d=g.Doom.__new__(g.Doom);d.can_walk=True;d.dead=False;d._read=lambda:None
class Engine:
 def make_action(self,a,n): pass
 def is_episode_finished(self): return False
d.g=Engine();assert d.step(1.0,2.0,0.0,True) is True
nan=float("nan")
for fn in (lambda:g.Thing("Demon",nan,0.2,1,False,True),lambda:g.Thing("Demon",0.1,-1,1,False,True),
 lambda:g.Thing("",0.1,0.2,1,False,True),lambda:g.Doom(level="bogus"),lambda:g.Doom(seed=-1),
 lambda:g.Doom(skill=99),lambda:g.Doom(panorama="yes"),lambda:d.step(nan),lambda:d.step(attack=1)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
