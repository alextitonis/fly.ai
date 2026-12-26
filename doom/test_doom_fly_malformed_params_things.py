import types
import numpy as np, fly
class B:
 dt=0.02
 def cells(self,*a): return np.array([0])
eye={"x":np.array([0.5]),"y":np.array([0.5])}
f=fly.Fly(B(),eye);assert f.features([])==[]
assert f.photoreceptors(np.zeros((240,320,3))).shape==(1,)
nan=float("nan");thing=types.SimpleNamespace(bearing=nan,size=0.1,shot=False,key=1)
for fn in (lambda:fly.Fly(B(),eye,mode="bogus"),lambda:fly.Fly(B(),eye,p={**fly.DEFAULT,"spread":0}),
 lambda:fly.Fly(B(),{"x":np.array([0.5]),"y":np.array([0.5,0.5])}),
 lambda:f.features([thing]),lambda:f.photoreceptors(np.zeros((240,320)))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
