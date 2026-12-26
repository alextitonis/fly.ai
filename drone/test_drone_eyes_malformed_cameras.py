import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m;return m
s=stub("sim",Thing=lambda *a:a);s.__path__=[];stub("sim.world",LEADER_RADIUS=0.1,PILLAR_RADIUS=0.2)
import eyes
eyes.use_cameras(("front",));assert list(eyes.CAMERAS)==["front"]
assert eyes.blobs(np.array([0,1,1,0],bool))==[(1,3)]
assert abs(float(eyes.hue_of(np.array([1.,0,0]))))<1e-6
nan=float("nan")
for fn in (lambda:eyes.use_cameras(("bogus",)),lambda:eyes.use_cameras(()),
 lambda:eyes.blobs(np.ones((2,2),bool)),lambda:eyes.hue_of(np.array([nan,0,0])),
 lambda:eyes.hue_of(np.array([1.,0])),lambda:eyes.merged([(0.0,-1.0)]),
 lambda:eyes.merged([(nan,0.1)]),lambda:eyes.PixelEyes((1,0,0),width=0),
 lambda:eyes.PixelEyes((2,0,0))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
assert list(eyes.CAMERAS)==["front"]
print("ok")
