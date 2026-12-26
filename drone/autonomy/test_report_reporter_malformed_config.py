import sys, types, os, importlib.util
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
def load(pkg,name):
    p=types.ModuleType(pkg); p.__path__=[D]; sys.modules[pkg]=p
    spec=importlib.util.spec_from_file_location(f"{pkg}.{name}",os.path.join(D,name+".py"))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{name}"]=m; spec.loader.exec_module(m); return m
core=load("autonomy","core"); rep=load("autonomy","report")
r=rep.Reporter(confirm=1); r.add(core.Detection("fire",1,2,0.9,0,"t"))
assert len(r.take_new())==1
for kw in ({"merge":float("nan")},{"merge":-1},{"merge":{"fire":float("inf")}},{"confirm":0},{"confirm":2.5},{"confirm":True}):
    try:
        rep.Reporter(**kw); raise AssertionError(kw)
    except ValueError: pass
print("ok")
