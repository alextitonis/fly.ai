import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m
stub("flybrain",FlyBrain=object)
stub("learning",of=lambda k,n:{"elig":0},value=lambda keys,look,n:np.zeros(24))
import imprint
c=object.__new__(imprint.Colours);c.pref=np.array([0.,90.]);c.kc=np.zeros(3)
assert imprint.Colours.drive(c,0)[0]==2.0
class Fake:
 kc=np.zeros(3)
 def look(self,hue,seed): return np.zeros(3)
nan=float("nan")
for fn in (lambda:imprint.Colours.drive(c,nan),lambda:imprint.Colours.drive(c,True),
 lambda:imprint.preference(Fake(),[],0),lambda:imprint.preference(Fake(),[1,1],0),
 lambda:imprint.preference(Fake(),[1],-1)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
