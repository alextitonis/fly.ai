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

import json, tempfile, os
import numpy as np
from pathlib import Path
tmp=Path(tempfile.mkdtemp())
stub("channels",SHOWS=[],assign_columns=lambda:None)
dec=stub("decode",META_PATH=tmp/"meta.json",READOUT_PATH=tmp/"readout.npz")
stub("flytalk",CONTEXTS={},NAMES=[],WING_MN=[],windows=lambda dt:(0,2))
import export_web as m
m.OUT=tmp/"radio.json"
def run(meta,arrs=None):
    dec.META_PATH.write_text(json.dumps(meta))
    np.savez(dec.READOUT_PATH,**(arrs or {"P":np.ones((2,3)),"mu":np.zeros(3),"sd":np.ones(3),"w":np.ones(3),"b":np.array([0.5])}))
    if m.OUT.exists(): m.OUT.unlink()
    m.main()
good={"fingerprint":{"dt":0.02},"rest":1.0,"cv_score":0.5}
run(good); assert json.loads(m.OUT.read_text())["dt"]==0.02
def badmeta(meta,arrs=None):
    try: run(meta,arrs)
    except ValueError:
        assert not m.OUT.exists(); return
    raise AssertionError("no ValueError")
for meta in ({"fingerprint":{"dt":float("nan")},"rest":1,"cv_score":0.5},
             {"fingerprint":{"dt":"0.02"},"rest":1,"cv_score":0.5},
             {"fingerprint":{"dt":-1},"rest":1,"cv_score":0.5},
             {"fingerprint":{"dt":True},"rest":1,"cv_score":0.5},
             {"fingerprint":{"dt":0.02},"rest":float("inf"),"cv_score":0.5},
             {"fingerprint":{"dt":0.02},"rest":1,"cv_score":"x"},
             {"rest":1,"cv_score":0.5},["x"]):
    badmeta(meta)
badmeta(good,{"P":np.full((2,3),float("nan")),"mu":np.zeros(3),"sd":np.ones(3),"w":np.ones(3),"b":np.array([0.])})
badmeta(good,{"P":np.ones(2),"mu":np.zeros(3),"sd":np.ones(3),"w":np.ones(3),"b":np.array([0.])})
badmeta(good,{"P":np.ones((2,3)),"mu":np.array([True,False,True]),"sd":np.ones(3),"w":np.ones(3),"b":np.array([0.])})
badmeta(good,{"mu":np.zeros(3)})
print("ok")
