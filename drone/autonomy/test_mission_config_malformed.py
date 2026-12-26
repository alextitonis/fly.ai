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
stub("pkg.beacon",fix_from=lambda *a:None)
stub("pkg.core",Command=object,Hardware=object,Pose=object,wrap=lambda x:x)
stub("pkg.detect",Detector=object); stub("pkg.energy",EnergyPolicy=object)
stub("pkg.land",Lander=object,PadFinder=object); stub("pkg.localize",Localizer=object)
stub("pkg.patrol",Route=object); stub("pkg.report",Reporter=object); stub("pkg.steer",Steerer=object)
m=load_pkg("mission","mission.py")
assert m.MissionConfig().height>0 and m.MissionConfig(fence=(0,0,10,10)).fence==(0,0,10,10)
bad(lambda:m.MissionConfig(height=float("nan")),lambda:m.MissionConfig(height=0),lambda:m.MissionConfig(height=True),
 lambda:m.MissionConfig(emergency=1.5),lambda:m.MissionConfig(emergency=-0.1),lambda:m.MissionConfig(descend=0),
 lambda:m.MissionConfig(look_every=float("inf")),lambda:m.MissionConfig(fence=(1,0,0,1)),
 lambda:m.MissionConfig(fence=(0,0,1)),lambda:m.MissionConfig(fence=(0,0,float("nan"),1)))
print("ok")
