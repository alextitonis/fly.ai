import sys, types
for n,a in (("events",{"Events":object}),("flybrain",{"FlyBrain":object}),
            ("flytalk",{"rewire":lambda *x:None}),
            ("imprint",{"A":0.0,"B":180.0,"ROUNDS":1,"Colours":object})):
    m=types.ModuleType(n); [setattr(m,k,v) for k,v in a.items()]; sys.modules[n]=m
import numpy as np, novel
mem=novel.Memory(2,3); mem.teach(np.array([[1.,0,0],[0,1,0]]),1.0)
fam,val=mem.read(np.array([[1.,0,0],[0,0,1]])); assert fam[0]>0.99 and fam[1]==0
assert novel.word(0.9,0.5)=="trained_colour" and novel.hue_gap(350,10)==20
for fn in (lambda:novel.Memory(0,3),lambda:novel.Memory(2,-1),lambda:novel.Memory(True,3),
           lambda:mem.teach(np.ones((1,3)),1.0),lambda:mem.teach(np.array([[float("nan")]*3]*2),1.0),
           lambda:mem.read(np.array([[1.,-1,0]]*2)),lambda:mem.teach(np.ones((2,3)),float("inf")),
           lambda:novel.word(float("nan"),0),lambda:novel.word(1.5,0),lambda:novel.hue_gap(float("nan"),0)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
