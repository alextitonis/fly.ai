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
from types import SimpleNamespace as NS
stub("jepa",CAMS=("front",),SAMPLE_S=0.2)
stub("jepa_fit",CLOSE=0.8,CMD_SCALE=1.0,MODELS=".",build_model=lambda **k:None)
import jepa_guard as m
class Brain:
    def cells(self,types): return np.array([0])
pb=m.PlainBrake(Brain(),volts=0.8)
pb.trees=[NS(distance=0.4,bearing=0.0)]
out=pb.extra(None); assert out and abs(out[0][1]-0.4)<1e-9
pb.trees=[NS(distance=2.0,bearing=0.0)]; assert pb.extra(None)==[]
bad(lambda:m.PlainBrake(Brain(),volts=float("nan")),lambda:m.PlainBrake(Brain(),volts=-1),
 lambda:m.PlainBrake(object()),lambda:m.JepaGuard(Brain(),model="../x"),
 lambda:m.JepaGuard(Brain(),model=""),lambda:m.JepaGuard(Brain(),thr=2),
 lambda:m.JepaGuard(Brain(),volts=0))
def with_trees(trees):
    pb.trees=trees; return lambda:pb.extra(None)
bad(with_trees([NS(distance=-0.1,bearing=0)]),with_trees([NS(distance=float("nan"),bearing=0)]),
 with_trees([NS(distance=0.4,bearing=float("inf"))]),with_trees([object()]),with_trees("trees"))
print("ok")
