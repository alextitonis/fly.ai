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
calls=[]
brain=NS(groups={"DNp01_L":[0],"DNp01_R":[1]})
stub("flybrain",FlyBrain=lambda:(calls.append(1),brain)[1])
stub("flybrain.eyes",Eyes=object,blob_for=lambda *a:None)
import experiment as m
m.run=lambda brain,scene,label:{}
sys.argv=["experiment.py"]; m.main(); assert calls==[1]
sys.argv=["experiment.py","extra"]; bad(lambda:m.main())
sys.argv=["experiment.py"]
for s in (float("nan"),float("inf"),1,0.5,"3",True):
    m.SECONDS=s; bad(lambda:m.main())
m.SECONDS=3.0
assert calls==[1]
print("ok")
