import sys, types, os, importlib.util
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
core=load("autonomy","core"); det=load("autonomy","detect")
class Cam(core.Camera):
    pitch=1.0; hfov=1.2
    def frame(self): return None
p=core.Pose(0,0,10,0,0); out=det.ground_point(p,Cam())
assert out[0]>0 and abs(out[1])<1e-9, out
for pose,u,v in [(core.Pose(float("nan"),0,10,0,0),0,0),(core.Pose(0,0,-1,0,0),0,0),
                 (p,float("inf"),0),(p,0,float("nan"))]:
    try:
        det.ground_point(pose,Cam(),u,v); raise AssertionError((pose,u,v))
    except ValueError: pass
print("ok")
