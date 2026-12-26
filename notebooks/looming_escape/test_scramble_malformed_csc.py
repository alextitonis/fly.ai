import numpy as np, scramble as s
ip,ix,w,c=s.scramble_csc([0,2,4,6],[1,2,0,2,0,1],[1.,-1,1,-1,1,-1],seed=1)
assert len(ix)==6 and np.all(np.isfinite(w))
for fn in (lambda:s.scramble_csc([0,3,2],[1,2,0],[1.,1,1],seed=1),
 lambda:s.scramble_csc([0,2,4,6],[1,3,0,2,0,1],[1.,-1,1,-1,1,-1],seed=1),
 lambda:s.scramble_csc([0,2,4,6],[1,2,0,2,0,1],[float("nan"),-1,1,-1,1,-1],seed=1),
 lambda:s.scramble_csc([0,2,4,6],[1.,2,0,2,0,1],[1.,-1,1,-1,1,-1],seed=1),
 lambda:s.scramble_csc([0,2,4,6],[1,2,0,2,0,1],[1.,-1,1,-1,1,-1],seed=-1),
 lambda:s.scramble_csc([0,2,4,6],[1,2,0,2,0,1],[1.,-1,1,-1,1,-1],seed=True)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
