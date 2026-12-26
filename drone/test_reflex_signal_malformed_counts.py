import sys, types, numpy as np
for name in ("cv2","gestures","flybrain"):
    sys.modules[name]=types.ModuleType(name)
sys.modules["gestures"].STEPS_PER_FRAME=10
sys.modules["flybrain"].FlyBrain=object
import reflex
r=reflex.Reflex.__new__(reflex.Reflex); r.r=np.array([0]); r.l=np.array([1])
r.brain=types.SimpleNamespace(dt=0.02)
sig=r.signal(np.array([[[10.0,0.0]]]))
assert sig[0] > 0, sig
for counts in (np.array([[[-1.0,0.0]]]), np.array([[[float("nan"),0.0]]]), np.zeros((1,0,2)), np.zeros((2,2))):
    try:
        r.signal(counts); raise AssertionError(counts.shape)
    except ValueError: pass
print("ok")
