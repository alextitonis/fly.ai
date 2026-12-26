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
class Tap:
    def __init__(self,r=0.25): self.r=r
    def __call__(self,want,dt): return bool(want)
stub("a.fly",Decision=object); stub("a.game",Game=object,State=lambda a,s:(a,s),Tap=Tap)
m=load_pkg("fruit","fruit.py",pkg="a.b")
g=m.FruitFall(); g.start(1); g.act(NS(left=True,right=False,escape=True,escape_side="L")); assert g.move<0
bad(lambda:g.start(True),lambda:g.start(1.5),lambda:g.start("1"),lambda:g.start(-1),
 lambda:g.act(NS(left=1,right=False,escape=False,escape_side="L")),
 lambda:g.act(NS(left=False,right="yes",escape=False,escape_side="L")),
 lambda:g.act(NS(left=False,right=False,escape=1,escape_side="L")),
 lambda:g.act(NS(left=False,right=False,escape=True,escape_side="X")))
print("ok")
