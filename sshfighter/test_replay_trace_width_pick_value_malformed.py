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
import numpy as np
stub("fly_fighter",JUMP_NEAR=1,detector_inputs=object,what_the_fly_sees=object)
stub("reservoir",COMPONENTS=(5,),HORIZON=15,LAMBDAS=(0.1,),bases_for=object,cv_attack=object,fit_logistic=object,fmt=object,folds=object,project=object,pick=lambda r:max(r,key=lambda g:r[g][0]))
stub("flybrain",FlyBrain=object); stub("flybrain.eyes",ENCODER={},Eyes=object,FeatureDetectors=object)
import replay as m
assert m.trace_width([(0,{"a":np.zeros((3,7))})])==7
assert m.pick_value({"a":(0.5,),"b":(0.9,)})==0.9
bad(lambda:m.trace_width([]),lambda:m.trace_width([(0,{})]),lambda:m.trace_width([(0,{"a":np.zeros((3,0))})]),
 lambda:m.pick_value({}),lambda:m.pick_value({"a":(float("nan"),)}),lambda:m.pick_value({"a":()}),lambda:m.pick_value(None))
print("ok")
