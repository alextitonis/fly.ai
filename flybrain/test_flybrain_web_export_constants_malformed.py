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
import numpy as np
from pathlib import Path
from scipy import sparse
tmp=Path(tempfile.mkdtemp()); data=tmp/"data"; data.mkdir()
np.savez(data/"brain.npz",superclass=np.array(["a","b"]),cell_type=np.array(["x","y"]),side=np.array(["L","R"]))
sparse.save_npz(data/"weights.npz",sparse.csr_matrix(np.array([[0.,1.],[-2.,0.]])))
class FlyBrain: dt=tau=gain=tonic=noise_hz=noise_amp=0.1
stub("flybrain.brain",FlyBrain=FlyBrain)
stub("flybrain.data",ensure_data=lambda d:data)
m=load_pkg("web","web.py",pkg="flybrain")
info=m.export_web(tmp/"out"); assert info["neurons"]==2 and info["parts"]
for i,(v,p) in enumerate(((0,100),(-1,100),("1",100),(True,100),(1,0),(1,-5),(1,1.5),(1,True))):
    m.VERSION,m.PART_BYTES=v,p; out=tmp/f"bad{i}"
    bad(lambda:m.export_web(out)); assert not out.exists()
m.VERSION,m.PART_BYTES=1,40_000_000
print("ok")
