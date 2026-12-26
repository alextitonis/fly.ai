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

from types import SimpleNamespace as NS
import fly as m
f=m.Fly.__new__(m.Fly); f.brain=NS(reset=lambda seed=None:None,step=lambda:None); f.dt=0.02; f.p=dict(m.DEFAULT)
f.reset(1,settle=0.04); f.configure(threshold=5.0); assert f.p["threshold"]==5.0
bad(lambda:f.reset(True),lambda:f.reset(1.5),lambda:f.reset("1"),lambda:f.reset(-1),
 lambda:f.reset(1,settle=-0.5),lambda:f.reset(1,settle=float("inf")),lambda:f.reset(1,settle=True),
 lambda:f.configure(threshold=float("nan")),lambda:f.configure(cap=-1),lambda:f.configure(target="1"),
 lambda:f.configure(spread=0),lambda:f.configure(rate_tau=0),lambda:f.configure(escape=True))
assert f.p["threshold"]==5.0
print("ok")
