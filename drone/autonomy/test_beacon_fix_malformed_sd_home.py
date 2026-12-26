import numpy as np, beacon
s=beacon.Sighting(0.0,0.5,0.0)
xy,R=beacon.fix_from(s,0.0,11.0,np.zeros(2),1.0,0.01,0.01,0.01)
assert xy[0] < 0 and abs(xy[1]) < 1e-9 and np.all(np.isfinite(R)), (xy,R)
for kw in ({"bearing_sd":float("nan")},{"depression_sd":-0.1},{"heading_sd":float("inf")},{"mast":float("nan")},{"home":np.zeros(3)},{"home":np.array([float("nan"),0.0])}):
    a=dict(s=s,x_heading=0.0,z=11.0,home=np.zeros(2),mast=1.0,bearing_sd=0.01,depression_sd=0.01,heading_sd=0.01); a.update(kw)
    assert beacon.fix_from(**a) is None, kw
print("ok")
