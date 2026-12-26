import sys, types, os, importlib.util
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
import numpy as np
core=load("autonomy","core"); steer=load("autonomy","steer")
s=steer.PlainSteer(); p=core.Pose(0,0,1,0,0)
c=s.command(p,np.array([10.0,0.0]),2.0); assert c.forward>0 and c.climb>0,c
for pose,goal,h in [(core.Pose(float("nan"),0,1,0,0),np.array([1.0,0]),1),
                    (p,np.array([float("inf"),0]),1),(p,np.array([1.0]),1),
                    (p,np.array([1.0,0,0]),1),(p,np.array([1.0,0]),float("nan"))]:
    try:
        s.command(pose,goal,h); raise AssertionError((pose,goal,h))
    except ValueError: pass
print("ok")
