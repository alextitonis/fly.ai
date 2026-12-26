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

import json, tempfile
from pathlib import Path
stub("pkg.energy",EnergyPolicy=object); stub("pkg.land",ArucoPadFinder=object,TrackedPad=object)
stub("pkg.localize",FusedLocalizer=object); stub("pkg.mission",Mission=object,MissionConfig=object)
stub("pkg.patrol",Lawnmower=object); stub("pkg.report",Reporter=object)
stub("pkg.sim_backend",GAP=1.0,HERE=Path("/tmp"),SimPadFinder=object,SimTruthDetector=object,_footprint=lambda *a:1.0,sim_hardware=lambda *a:None)
stub("pkg.steer",BrainSteer=object,PlainSteer=object)
m=load_pkg("run_sim","run_sim.py")
tmp=Path(tempfile.mkdtemp()); d=tmp/"test2"; d.mkdir()
for tag in "brp":
    for seed in range(9921,9929):
        (d/f"{tag}{seed}.json").write_text(json.dumps(dict(route_progress=1.0,pos_err_median=1.0,found={"x":"1/2"},false_finds=0,seed=seed,failed=None)))
m.OUT=tmp; m.score(2)
bad(lambda:m.score(True),lambda:m.score(0),lambda:m.score(7),lambda:m.score(-1),lambda:m.score(2.5),lambda:m.score("2"),lambda:m.score(None))
print("ok")
