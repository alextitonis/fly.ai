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

calls=[]
class Fly:
    def __init__(self,*a): calls.append(a); self.brain=object()
class Readout:
    def __init__(self,p): self.move=object()
stub("flybrain"); stub("flybrain.eyes",FeatureDetectors=lambda brain,**kw:object())
stub("fly_fighter",Fly=Fly,play=lambda fly,args,dash:calls.append("play"))
stub("reservoir",Readout=Readout)
import ab as m
def run(*argv):
    sys.argv=["ab.py","--user","FLYBRAIN","--rounds","1",*argv]; m.main()
run(); assert calls.count("play")==2
n=len(calls)
bad(lambda:run("--rounds","0"),lambda:run("--rounds","-1"),lambda:run("--flies","0"),
    lambda:run("--flies","-2"),lambda:run("--seed","-1"),lambda:run("--char",""),
    lambda:run("--char"," "),lambda:run("--identity",""))
sys.argv=["ab.py","--user"," ","--rounds","1"]; bad(lambda:m.main())
orig=m.ARMS
for arms in ([], [("x",{"loom_size":float("nan")},"r.npz")], [("x",{},"r.npz"),("x",{},"s.npz")],
             [("",{},"r.npz")], [("x",{},"r.txt")], [("x",{"a":True},"r.npz")]):
    m.ARMS=arms; bad(lambda:run())
m.ARMS=orig
assert len(calls)==n
print("ok")
