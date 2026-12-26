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
stub("flybrain",FlyBrain=object); stub("flytalk",rewire=lambda *a,**k:None)
import compass as m
assert float(m.wrap(190))==-170 and float(m.wrap(-190))==170
assert np.allclose(m.wrap([0,360]),[0,0])
x=np.ones((12,3)); heads=np.arange(12)*30.0
bad(lambda:m.wrap(float("nan")),lambda:m.wrap(float("inf")),lambda:m.wrap(True),lambda:m.wrap("90"),
 lambda:m.wrap(None),lambda:m.wrap([0,float("nan")]),
 lambda:m.decode(np.full((12,3),np.nan),heads),lambda:m.decode(-x,heads),lambda:m.decode(x,heads[:6]),
 lambda:m.decode(x,np.full(12,np.nan)),lambda:m.decode(np.ones((4,3)),heads[:4]),
 lambda:m.decode(np.ones(12),heads),lambda:m.decode(np.ones((12,3),bool),heads),
 lambda:m.summary({},heads),lambda:m.summary({"lit":{}},heads),
 lambda:m.summary({"lit":{"EPG":x}},heads[:3]),lambda:m.summary("counts",heads),
 lambda:m.summary({"lit":{"EPG":np.full((12,3),np.nan)}},heads))
print("ok")
