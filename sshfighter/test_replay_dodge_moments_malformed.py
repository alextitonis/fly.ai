import sys,types
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def bad_exit(*fns):
    for fn in fns:
        try: fn()
        except (ValueError,SystemExit): continue
        raise AssertionError("no ValueError/SystemExit")

import numpy as np
stub("fly_fighter",JUMP_NEAR=60.0,detector_inputs=lambda st:(None,[],0.0),
     what_the_fly_sees=lambda st:[])
stub("reservoir",COMPONENTS=(5,20,60),HORIZON=15,LAMBDAS=(0.1,),bases_for=lambda X,ks:{k:None for k in ks},
     cv_attack=lambda *a:{},fit_logistic=lambda X,y,lam:(np.zeros(X.shape[1]),0.0),
     fmt=lambda v:"x",folds=lambda pm:[],pick=lambda r:max(r),project=lambda b,X:X)
stub("flybrain",FlyBrain=object)
stub("flybrain.eyes",ENCODER={},Eyes=object,FeatureDetectors=object)
import replay as m
def make(jump=True,hp_drop=True):
    frames=[]
    for i in range(32):
        you={"x":0,"y":0,"hp":90 if (hp_drop and i>=5) else 100,"actionable":True}
        st={"phase":"fight","round":1,"you":you,"opp":{"x":50,"hp":100,"hitboxActive":False},
            "projectiles":[{"ownedBy":"opponent","x":-10,"vx":1,"dangerous":True,"canHit":True}] if i==0 else []}
        frames.append({"state":st,"jump_random":jump if i==0 else False})
    return frames
out=m.dodge_moments(make())
assert len(out)==1 and out[0][0]==0 and out[0][1]==1.0 and out[0][2]==1.0, out
bad(lambda:m.dodge_moments("x"),lambda:m.dodge_moments([[]]),
 lambda:m.dodge_moments(make(jump="yes")))
f=make(); f[5]["state"]["you"]["hp"]=float("nan")
bad(lambda:m.dodge_moments(f))
f=make(); f[0]["state"]["you"]["y"]="ground"
bad(lambda:m.dodge_moments(f))
f=make(); f[0]["state"]["you"]["actionable"]="yes"
bad(lambda:m.dodge_moments(f))
print("ok")
