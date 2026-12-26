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
    def __init__(self,r=0.25): pass
    def __call__(self,want,dt): return bool(want)
class WebGame:
    def tick(self,seconds): return ("ticked",seconds)
stub("a.fly",Decision=object,Thing=object); stub("a.game",Tap=Tap); stub("a.b.web",WebGame=WebGame)
m=load_pkg("flappy","flappy.py",pkg="a.b")
f=m.Flappy(); pressed=[]
f.page=NS(clock=NS(run_for=lambda ms:None),keyboard=NS(press=pressed.append),evaluate=lambda js:{"alive":True})
assert f.ready(1)=={"alive":True}; assert f.tick(0.02)==("ticked",0.02)
f.act(NS(left=True)); assert pressed
bad(lambda:f.ready(True),lambda:f.ready(1.5),lambda:f.ready("1"),lambda:f.ready(-1),
 lambda:f.tick(0),lambda:f.tick(-0.02),lambda:f.tick(float("nan")),lambda:f.tick(True),lambda:f.tick("0.02"),
 lambda:f.act(NS(left=1)),lambda:f.act(NS(left="yes")),lambda:f.act(NS()))
assert f.dt==0.02
print("ok")
