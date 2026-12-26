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
class Tap:
    def __init__(self,refractory=0.25): self.refractory=refractory
    def __call__(self,want,dt): return bool(want)
stub("pkg.fly",Decision=object)
stub("pkg.game",Game=object,State=lambda alive,score:(alive,score),Tap=Tap)
m=load_pkg("web","web.py",pkg="pkg.sub")

g=m.WebGame.__new__(m.WebGame); g._ms_carry=0.0
g.page=NS(clock=NS(run_for=lambda ms:None),evaluate=lambda *a:None)
g.advance(0.1); assert g.tick(0.1)==(True,0.0)
bad(lambda:g.advance(float("nan")),lambda:g.advance(-1),lambda:g.advance(True),lambda:g.advance("1"),
 lambda:g.tick(float("inf")),lambda:g.tick(-0.5))
print("ok")
