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
from types import SimpleNamespace as NS
stub("pkg.fly",Decision=object,Thing=lambda *a:a)
stub("pkg.game",Game=object,State=lambda alive,score:(alive,score))
m=load_pkg("doom","doom.py",pkg="pkg.sub")
g=m.Doom.__new__(m.Doom); g.clock=0.0; g.dead=False; g.kills=0; g.can_walk=True; g.action=[0,0,0,0]
assert g.tick(0.001)==(True,0)
g.act(NS(turn_hz=1.0,escape=True,escape_side="L")); assert g.action[3]==1.0
bad(lambda:m.Doom(level="bogus"),lambda:m.Doom(skill=0),lambda:m.Doom(skill=6),lambda:m.Doom(skill=True),lambda:m.Doom(skill=2.5),
 lambda:g.tick(float("nan")),lambda:g.tick(-1),lambda:g.act(NS(turn_hz=float("nan"),escape=False,escape_side=None)),
 lambda:g.act(NS(turn_hz=0.0,escape="yes",escape_side=None)),lambda:g.act(NS(turn_hz=0.0,escape=True,escape_side="X")))
print("ok")
