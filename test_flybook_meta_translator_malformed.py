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
    if pkg not in sys.modules:
        p=types.ModuleType(pkg); p.__path__=[]; sys.modules[pkg]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m
import numpy as np
class Readout:
    @staticmethod
    def fit(*a,**k): return "translator"
stub("flybrain"); stub("flybrain.reservoir",Readout=Readout)
stub("flytalk",BEHAVIOUR=[],BIN_S=1,EAR_CAP=1,NAMES=["a","b"],ROOT=".",Counter=object,
 context_injector=None,decode=lambda X,y,n:np.eye(2),describe=None,ear_cells=None,envelope=None,
 make_brain=None,reaction_quantities=None,silence_reference=None,song_features=lambda s,dt:np.ones((2,2)),
 wing_groups=None,windows=None)
import flybook as m
class Fake(dict):
    @property
    def files(self): return list(self)
assert m.load_meta(Fake(dt=0.02,refractory=0.0))["dt"]==0.02
assert m.train_translator(Fake(songs=np.ones((2,2)),labels=np.array([0,1])),0.02)[0]=="translator"
bad(lambda:m.load_meta(Fake(dt=float("nan"))),lambda:m.load_meta(Fake(dt=0)),
 lambda:m.load_meta(Fake(refractory=-1)),lambda:m.load_meta(Fake(refractory=float("inf"))),
 lambda:m.train_translator(Fake(songs=np.ones((2,2)),labels=np.array([0,1])),float("nan")),
 lambda:m.train_translator(Fake(songs=np.ones((2,2)),labels=np.array([0,1])),0))
print("ok")
