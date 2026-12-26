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
from pathlib import Path
class FakeDirector:
    def __init__(self,*a,**k): pass
stub("pkg.film",AMBER=1,FPS=30,KIND={},MINT=2,RED=3,Director=FakeDirector,_yaw=lambda x:x)
stub("pkg.run_team"); stub("pkg.sim_backend",HERE=Path("."),_footprint=lambda *a:1.0)
stub("pkg.team",APART=1.0,pad_offsets=lambda *a:[])
stub("forest")
m=load_pkg("film_team","film_team.py")
assert m.TeamDirector(Path("x.mp4"),960,540,2,3,None,"f").n==3
bad(lambda:m.TeamDirector(Path("x.mp4"),0,540,2,3,None,"f"),
 lambda:m.TeamDirector(Path("x.mp4"),960,540,2,True,None,"f"),
 lambda:m.TeamDirector(Path("x.mp4"),960,540,0,3,None,"f"),
 lambda:m.TeamDirector(Path("x.mp4"),960,540,2,3,(600,300),"f"),
 lambda:m.TeamDirector(Path("x.mp4"),960,540,2,3,(300,),"f"),
 lambda:m.TeamDirector(Path("x.mp4"),960,540,2,3,None,42))
print("ok")
