import numpy as np, eyes
az=np.linspace(-1,1,11)
lum=eyes.render(az,[eyes.Blob(0,0.2,1.0)]); assert lum.min()==0 and lum.max()<=eyes.BACKGROUND
assert eyes.blob_for(10,5,0.5).darkness==0.5
for blobs in [[eyes.Blob(0,0.2,2.0)],[eyes.Blob(0,0.2,-0.5)],[eyes.Blob(float("nan"),0.2,0.5)],
              [eyes.Blob(0,-0.2,0.5)],[eyes.Blob(0,float("inf"),0.5)]]:
    try:
        eyes.render(az,blobs); raise AssertionError(blobs)
    except ValueError: pass
for args in [(float("nan"),5,0.5),(10,-1,0.5),(10,5,1.5),(10,5,float("inf"))]:
    try:
        eyes.blob_for(*args); raise AssertionError(args)
    except ValueError: pass
print("ok")
