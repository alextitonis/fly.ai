import sys, types, os, importlib.util, numpy as np
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
core=load("autonomy","core"); land=load("autonomy","land")
cmd,done=land.Lander().command(np.array([0.0,0.0]),core.Pose(0,0,0.1,0,0),np.zeros(2))
assert done and cmd.climb<0,(cmd,done)
class F(land.PadFinder):
    def find(self,frame,pose,camera): return None
assert land.TrackedPad(F()).find(None,core.Pose(0,0,1,0,0),None) is None
for kw in ({"descend":-0.5},{"descend":float("nan")},{"centred":0},{"gain":-1},{"face":float("inf")},{"touch_dist":-0.1}):
    try:
        land.Lander(**kw); raise AssertionError(kw)
    except ValueError: pass
for kw in ({"hold":-1},{"hold_low":float("nan")},{"low":-1}):
    try:
        land.TrackedPad(F(),**kw); raise AssertionError(kw)
    except ValueError: pass
print("ok")
