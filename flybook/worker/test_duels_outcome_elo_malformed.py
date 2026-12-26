import sys, types
for n,a in (("episode",{"DT":0.02}),("patch",{"FRAME_EVERY":1,"PatchRunner":object})):
    m=types.ModuleType(n); [setattr(m,k,v) for k,v in a.items()]; sys.modules[n]=m
import numpy as np, duels
assert duels.outcome("quickdraw",3,5)==1.0 and duels.outcome("stare",3,5)==0.0
assert duels.outcome("stare",None,5)==1.0 and duels.elo_delta(1000,1000,1.0)==16
assert duels.matchmake([{"id":c,"elo":1000+i*10} for i,c in enumerate("abcd")],1,np.random.default_rng(0))
for fn in (lambda:duels.outcome("bogus",1,2),lambda:duels.outcome("stare",-1,2),
           lambda:duels.outcome("stare",True,2),lambda:duels.outcome("stare",1.5,2),
           lambda:duels.elo_delta(1000,1000,float("nan")),lambda:duels.elo_delta(1000,1000,2),
           lambda:duels.elo_delta(float("inf"),1000,0.5),
           lambda:duels.matchmake([],-1,np.random.default_rng(0)),
           lambda:duels.matchmake([],1.5,np.random.default_rng(0))):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
