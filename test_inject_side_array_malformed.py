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

import tempfile
import numpy as np, pandas as pd
from pathlib import Path
from types import SimpleNamespace as NS
tmp=Path(tempfile.mkdtemp()); state={}
stub("pyarrow"); stub("pyarrow.feather",read_table=lambda *a,**k:NS(to_pandas=lambda:state["df"]))
stub("flybrain",DATA=tmp,FlyBrain=object)
import inject as m
def run(ids,df):
    np.savez(tmp/"brain.npz",ids=np.array(ids)); state["df"]=df; return m.side_array(object())
good=pd.DataFrame({"bodyId":[1,2,3],"somaSide":["L",None,"r"],"rootSide":["R","L","L"]})
assert list(run([1,2,3],good))==["L","L","R"]
bad(lambda:run([1,2,3],pd.DataFrame({"bodyId":[1,1,3],"somaSide":["L","R","L"],"rootSide":["L"]*3})),
    lambda:run([1,2,3],pd.DataFrame({"bodyId":[1,2,3],"somaSide":["X","L","R"],"rootSide":["L"]*3})),
    lambda:run([1,2,3],pd.DataFrame({"bodyId":[1,2,3],"somaSide":[123,"L","R"],"rootSide":["L"]*3})),
    lambda:run([1,1,3],good),lambda:run([],good),
    lambda:run([1,2,3],pd.DataFrame({"bodyId":[1,2,3],"somaSide":["L"]*3})))
print("ok")
