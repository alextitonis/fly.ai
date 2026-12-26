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
from types import SimpleNamespace as NS
stub("actions",ActionReader=object)
stub("episode",AMOUNT=1.0,DT=0.02,Episodes=object)
stub("settings",clean=lambda s:s)
import patch as m
r=m.PatchRunner.__new__(m.PatchRunner); r.eps=NS(stim=10)
res={"peak":np.array([[0.1,0.,0.]]),"social":np.array([[1.,0.,0.]]),"source":np.zeros((1,3,1))}
assert r.cause(res,0)["channel"]=="loom"
bad(lambda:r.cause(res,-1),lambda:r.cause(res,5),lambda:r.cause(res,True),
 lambda:r.cause(res,0,{"kind":"bogus","threshold":0.1}),
 lambda:r.cause(res,0,{"kind":"peak","threshold":float("nan")}),
 lambda:r.cause({"peak":np.array([[float("nan"),0.,0.]]),"social":res["social"]},0),
 lambda:r.cause({},0))
print("ok")
