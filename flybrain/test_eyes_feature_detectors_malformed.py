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
import eyes as m
e=m.Eyes(np.linspace(-1,1,9)); out=e.drive([m.Blob(0,0.2,1.0)])
assert out.shape==(9,) and np.all((0<=out)&(out<=1))
class Brain:
    def cells(self,types,side): return np.array([0,1])
fd=m.FeatureDetectors(Brain())
drive=fd.inject(opp=(-20,10),shots=[("s",20,5)],threat=0.5)
assert drive and all(np.all(np.isfinite(a)) for _,a in drive)
bad(lambda:m.Eyes(np.array([float("nan")])),lambda:m.Eyes(np.array([2.0])),
 lambda:m.Eyes(np.array([True])),lambda:m.Eyes(np.ones((2,2))),lambda:m.Eyes([]),
 lambda:e.drive("blobs"),lambda:e.drive([object()]),
 lambda:m.FeatureDetectors(Brain(),cap=float("nan")),lambda:m.FeatureDetectors(Brain(),loom_gain=-1),
 lambda:m.FeatureDetectors(Brain(),cap=0),lambda:m.FeatureDetectors(Brain(),chase_base="x"),
 lambda:m.FeatureDetectors(object()),
 lambda:fd.inject(opp=(float("nan"),10)),lambda:fd.inject(opp=(10,-1)),lambda:fd.inject(opp=(10,)),
 lambda:fd.inject(opp="left"),lambda:fd.inject(shots=[("s",10)]),lambda:fd.inject(shots=[("s",10,-1)]),
 lambda:fd.inject(shots="shot"),lambda:fd.inject(opp=(10,5),threat=float("nan")),
 lambda:fd.inject(opp=(10,5),threat=2),lambda:fd.inject(opp=(True,5)))
print("ok")
