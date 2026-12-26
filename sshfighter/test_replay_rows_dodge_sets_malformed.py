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
def load_pkg(modname,filename,pkg="pkg"):
    import importlib.util
    parts=pkg.split(".")
    for i in range(len(parts)):
        q=".".join(parts[:i+1])
        if q not in sys.modules:
            p=types.ModuleType(q); p.__path__=[]; sys.modules[q]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m

import numpy as np
stub("fly_fighter",JUMP_NEAR=10,detector_inputs=lambda st:(),what_the_fly_sees=lambda st:[])
stub("reservoir",COMPONENTS=(),HORIZON=5,LAMBDAS=(),bases_for=None,cv_attack=None,fit_logistic=None,fmt=None,folds=None,pick=None,project=None)
stub("flybrain",FlyBrain=object); stub("flybrain.eyes",ENCODER={"cap":1.0},Eyes=object,FeatureDetectors=object)
import replay as m
traces={0:np.array([[1.,2.],[3.,4.]]),1:np.array([[5.,6.],[7.,8.]])}
assert m.rows(traces,[1,0],1,2).tolist()==[[7.,8.],[3.,4.]]
matches=[([],[],[(0,1.0,0.0,[1.,2.,3.,4.])],traces)]
assert m.dodge_sets(matches,None)[0][0].shape==(1,4)
assert m.dodge_sets(matches,0)[0][0].shape==(1,2)
bad(lambda:m.rows(traces,[0],-1,2),lambda:m.rows(traces,[0],True,2),lambda:m.rows(traces,[0.0],0,2),
 lambda:m.rows(traces,[9],0,2),lambda:m.rows(traces,[0],0,0),lambda:m.rows({0:np.array([[float("nan"),1.]])},[0],0,2),
 lambda:m.rows({0:np.array([[1.,2.,3.]])},[0],0,2),lambda:m.dodge_sets(matches,True),lambda:m.dodge_sets(matches,-1),
 lambda:m.dodge_sets(matches,0.0),lambda:m.dodge_sets("x",None),
 lambda:m.dodge_sets([([],[],[(0,2.0,0.0,[1.,2.,3.,4.])],traces)],None),
 lambda:m.dodge_sets([([],[],[(0,1.0,0.0,[float("nan"),2.,3.,4.])],traces)],None),
 lambda:m.dodge_sets([([],[],[(0,1.0,0.0,[1.,2.])],traces)],None))
print("ok")
