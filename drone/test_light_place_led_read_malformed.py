import sys,types
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m
stub("cv2");stub("mujoco");stub("forest",ForestSim=object)
import light
az,el,here,led=light.place_led(np.random.default_rng(0),5.0);assert np.all(np.isfinite(led))
for fn in (lambda:light.place_led(np.random.default_rng(0),0),
 lambda:light.place_led(np.random.default_rng(0),-1),
 lambda:light.place_led(np.random.default_rng(0),float("nan")),
 lambda:light.read(np.zeros((0,4,4))),lambda:light.read(np.zeros((4,4))),
 lambda:light.read(np.full((3,4,4),float("nan")))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
