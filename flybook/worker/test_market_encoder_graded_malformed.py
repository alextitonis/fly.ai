import sys,types
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m
stub("market");stub("minds");stub("actions",ActionReader=object,profile_key=lambda s:"")
stub("episode",Episodes=object);stub("settings",clean=lambda s:s)
import market_encoder_eval as me
log=[{"s":float(i),"did":["walked"] if i>=20 else []} for i in range(30)]
assert me.graded(log,"s","walked")["n"]==30
bad=[dict(r) for r in log];bad[0]={"s":0.0,"did":"walked"}
nan=[dict(r) for r in log];nan[0]={"s":float("nan"),"did":[]}
for fn in (lambda:me.graded(bad,"s","walked"),lambda:me.graded(nan,"s","walked"),
 lambda:me.graded(log,"s","walked",flip="yes"),lambda:me.graded({},"s","walked"),
 lambda:me.graded([{"s":1.0}],"s","walked")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
