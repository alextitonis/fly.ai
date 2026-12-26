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

stub("pkg.fly",Fly=object); stub("pkg.game",Game=object,State=object)
m=load_pkg("runner","runner.py")
r=m.Result("fruit",1,2.0,3.0,True,{"left":1},0.5); assert "score 2" in str(r)
bad(lambda:m.Result("",1,0,0,True),lambda:m.Result("fruit",True,0,0,True),lambda:m.Result("fruit",-1,0,0,True),
 lambda:m.Result("fruit",1,float("nan"),0,True),lambda:m.Result("fruit",1,-1,0,True),
 lambda:m.Result("fruit",1,0,float("inf"),True),lambda:m.Result("fruit",1,0,-1,True),
 lambda:m.Result("fruit",1,0,0,"yes"),lambda:m.Result("fruit",1,0,0,True,{"left":-1}),
 lambda:m.Result("fruit",1,0,0,True,{"left":True}),lambda:m.Result("fruit",1,0,0,True,[],wall=float("nan")),
 lambda:m.Result("fruit",1,0,0,True,{},clip=""))
print("ok")
