import geo
h=geo.HomeFrame(0,0); x,y,z=h.to_local(0,0.001,5)
assert 100<x<120 and y==0 and z==5,(x,y,z)
for args in [(float("nan"),0),(90,0),(0,181),(0,float("inf"))]:
    try:
        geo.HomeFrame(*args); raise AssertionError(args)
    except ValueError: pass
for args in [(float("nan"),0),(91,0),(0,999)]:
    try:
        h.to_local(*args); raise AssertionError(args)
    except ValueError: pass
print("ok")
