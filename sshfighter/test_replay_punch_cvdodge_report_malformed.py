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

import numpy as np, math
stub("scipy"); stub("scipy.special",expit=lambda x:1/(1+np.exp(-x)))
stub("fly_fighter",JUMP_NEAR=30.0,detector_inputs=lambda s:None,what_the_fly_sees=lambda s:None)
stub("reservoir",COMPONENTS=(5,),HORIZON=15,LAMBDAS=(1.0,),
 bases_for=lambda X,ks:{k:None for k in ks},cv_attack=lambda *a:None,
 fit_logistic=lambda X,y,lam:(np.zeros(X.shape[1]),0.0),fmt=lambda v:"x",folds=lambda p:[],
 pick=lambda r:next(iter(r)),project=lambda basis,X:X)
stub("flybrain",FlyBrain=object); stub("flybrain.eyes",ENCODER={},Eyes=object,FeatureDetectors=object)
import replay as m
match=(None,[(0,10.0,1)],None,{0:np.zeros((1,3),np.float32)})
assert math.isnan(m.punch_auc([match],0))
X=np.ones((4,2)); j=np.array([0,0,1,1]); h=np.array([0,1,0,1])
out=m.cv_dodge([(X,j,h),(X,j,h)],[(None,1.0)]); assert (None,1.0) in out
small=[(None,None,[(0,1,0,[0,0,0,0])],{0:np.zeros((1,4),np.float32)})]
assert math.isnan(m.dodge_report(small,0))
bad(lambda:m.punch_auc([match],True),lambda:m.punch_auc([match],-1),lambda:m.punch_auc([],0),
 lambda:m.punch_auc("matches",0),lambda:m.punch_auc([(None,[(0,10.0,2)],None,{0:np.zeros((1,3))})],0),
 lambda:m.punch_auc([(None,[(True,10.0,1)],None,{0:np.zeros((1,3))})],0),
 lambda:m.cv_dodge([(X,j,h)],[]),lambda:m.cv_dodge([(X,j,h)],[(None,1.0),(None,1.0)]),
 lambda:m.cv_dodge([(X,j,h)],[(True,1.0)]),lambda:m.cv_dodge([(X,j,h)],[(None,float("nan"))]),
 lambda:m.cv_dodge([(np.full((4,2),float("nan")),j,h)],[(None,1.0)]),
 lambda:m.cv_dodge([(X,np.array([0,0,1,2]),h)],[(None,1.0)]),
 lambda:m.cv_dodge([(X,j,np.array([0,1,0]))],[(None,1.0)]),lambda:m.cv_dodge("x",[(None,1.0)]),
 lambda:m.dodge_report(small,True),lambda:m.dodge_report(small,-1),lambda:m.dodge_report([],0))
print("ok")
