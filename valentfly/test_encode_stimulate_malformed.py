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

import encode as m
e=m.Encoder.__new__(m.Encoder); e.idx=[[1,2],[3]]
assert e.stimulate(1,0.5)==([3],0.5)
bad(lambda:e.stimulate(-1,0.5),lambda:e.stimulate(2,0.5),lambda:e.stimulate(True,0.5),
 lambda:e.stimulate(0.0,0.5),lambda:e.stimulate("0",0.5),lambda:e.stimulate(0,float("nan")),
 lambda:e.stimulate(0,-0.5),lambda:e.stimulate(0,float("inf")),lambda:e.stimulate(0,True))
print("ok")
