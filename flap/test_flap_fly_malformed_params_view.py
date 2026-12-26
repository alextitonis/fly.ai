import numpy as np, fly
class B:
 dt=0.02
 def cells(self,*a): return np.array([0])
f=fly.Fly(B()); v=fly.View(0,100,100,200,100,True,0)
assert f.eyes(v)==(0.5,0.5)
nan=float("nan")
for fn in (lambda:fly.Fly(B(),p={**fly.DEFAULT,"spread":0}),lambda:fly.Fly(B(),mode="bogus"),
 lambda:fly.Fly(B(),p={**fly.DEFAULT,"bogus":1}),lambda:fly.Fly(B(),p={**fly.DEFAULT,"volts":nan}),
 lambda:f.eyes(fly.View(0,nan,100,200,100,True,0)),lambda:f.eyes(fly.View(0,100,100,-5,100,True,0)),
 lambda:f.eyes(fly.View(0,100,100,200,100,True,-1))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
