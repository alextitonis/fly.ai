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
stub("flybrain",FlyBrain=object); stub("flybrain.eyes",ENCODER={"cap":1.0,"gain":2.0},Eyes=object,FeatureDetectors=object)
import replay as m
assert list(m.encoder_arrays([{"cap":0.5},{}])["cap"])==[0.5,1.0]
assert m.fighting({"phase":"fight","you":{"x":1},"opp":{"x":2}})
assert not m.fighting({"phase":"intro","you":{},"opp":{}})
st={"you":{"x":10},"projectiles":[{"ownedBy":"opponent","x":8,"vx":3},{"ownedBy":"opponent","x":0,"vx":1}]}
assert m.nearest_shot(st)==(2,3)
bad(lambda:m.encoder_arrays([]),lambda:m.encoder_arrays([{"nope":1}]),lambda:m.encoder_arrays([{"cap":float("nan")}]),
 lambda:m.encoder_arrays([{"cap":True}]),lambda:m.encoder_arrays([{"cap":"1"}]),lambda:m.encoder_arrays({"cap":1}),
 lambda:m.fighting({"phase":"fight","you":"x","opp":{}}),lambda:m.fighting({"phase":"fight","you":{},"opp":1}),
 lambda:m.fighting("fight"),lambda:m.fighting(None),
 lambda:m.nearest_shot({"you":{"x":float("nan")},"projectiles":[]}),
 lambda:m.nearest_shot({"you":{"x":10},"projectiles":[{"ownedBy":"opponent","x":float("nan"),"vx":1}]}),
 lambda:m.nearest_shot({"you":{"x":10},"projectiles":[{"ownedBy":"opponent","x":8,"vx":float("inf")}]}),
 lambda:m.nearest_shot({"you":{"x":10},"projectiles":"x"}),lambda:m.nearest_shot({"projectiles":[]}),
 lambda:m.nearest_shot({"you":{"x":10},"projectiles":[{"ownedBy":"opponent","x":8,"vx":True}]}))
print("ok")
