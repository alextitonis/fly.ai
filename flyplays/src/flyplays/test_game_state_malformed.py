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

stub("pkg.fly",Decision=object,Thing=object)
m=load_pkg("game","game.py")
assert m.State().alive and m.State(False,3).score==3
bad(lambda:m.State("yes"),lambda:m.State(1),lambda:m.State(True,float("nan")),lambda:m.State(True,float("inf")),
 lambda:m.State(True,True),lambda:m.State(True,-1),lambda:m.State(True,"3"))
print("ok")
