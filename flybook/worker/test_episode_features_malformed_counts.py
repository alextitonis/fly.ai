import sys, types
for n,a in (("fastbrain",{"FastBrain":object}),("flybrain",{"FlyBrain":object}),
            ("flytalk",{"WING_MN":[]}),
            ("settings",{"DIAL_LEVELS":{},"DIALS":[],"SENSE_OF":{},"clean":lambda s:s})):
    m=types.ModuleType(n); [setattr(m,k,v) for k,v in a.items()]; sys.modules[n]=m
import numpy as np, episode
out=episode.features(np.array([[0.,3.]])); assert out.shape==(1,2) and abs(out[0,1]-np.log(4))<1e-9
for fn in (lambda:episode.features(np.array([[-1.]])),lambda:episode.features(np.array([[float("nan")]])),
           lambda:episode.features(np.array([1.,2.])),lambda:episode.Episodes(0),
           lambda:episode.Episodes(-2),lambda:episode.Episodes(1.5),lambda:episode.Episodes(2,seed="x")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
