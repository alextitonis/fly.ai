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

import numpy as np
core=load_pkg("core","core.py")
m=load_pkg("report","report.py")
r=m.Reporter(confirm=2)
d=core.Detection("fire",1.0,2.0,0.9,0.0,"smoke.py")
r.add(d); r.add(core.Detection("fire",1.1,2.0,0.95,1.0,"smoke.py"))
assert len(r.confirmed())==1 and len(r.take_new())==1
bad(lambda:r.add(core.Detection("fire",float("nan"),2,0.9,0,"s")),
 lambda:r.add(core.Detection("fire",1,2,1.5,0,"s")),
 lambda:r.add(core.Detection("",1,2,0.9,0,"s")),
 lambda:r.add(core.Detection("fire",1,2,0.9,float("inf"),"s")),
 lambda:r.add(core.Detection("fire",1,2,True,0,"s")),
 lambda:r.add(object()),lambda:r.log(""),lambda:r.log("event",score=float("nan")),
 lambda:r.log("event",score=float("inf")),lambda:r.log(3),lambda:r.log("event",bad=object()))
print("ok")
