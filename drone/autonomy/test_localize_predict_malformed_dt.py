import sys, types, os, importlib.util
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
import numpy as np
core=load("autonomy","core"); loc=load("autonomy","localize")
f=loc.FusedLocalizer(); f.predict(core.Motion(1,0,0,None,2,0.1),0.1)
assert f.pose().x>0 and np.isfinite(f.pose().sigma)
for m,dt in [(core.Motion(1,0,0,None,2,0.1),-0.1),(core.Motion(1,0,0,None,2,0.1),float("nan")),
             (core.Motion(float("nan"),0,0,None,2,0.1),0.1),
             (core.Motion(1,0,float("inf"),None,2,0.1),0.1),
             (core.Motion(1,0,0,float("nan"),2,0.1),0.1)]:
    try:
        loc.FusedLocalizer().predict(m,dt); raise AssertionError((m,dt))
    except ValueError: pass
try:
    loc.FusedLocalizer(float("nan"),0,0); raise AssertionError("reset nan")
except ValueError: pass
print("ok")
