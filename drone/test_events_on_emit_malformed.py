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

import events as m
e=m.Events(); seen=[]; hook=lambda ev:seen.append(ev.name)
e.on("loom",hook); assert e.emit("loom",1.0); assert seen==["loom"]; e.off("loom",hook)
bad(lambda:e.on("",hook),lambda:e.on(1,hook),lambda:e.on("loom",None),lambda:e.on("loom","x"),
 lambda:e.off("loom",hook),lambda:e.off("nope",hook),lambda:e.off("",hook),
 lambda:e.emit("",1.0),lambda:e.emit(1,1.0),lambda:e.emit("loom",float("nan")),
 lambda:e.emit("loom",-1.0),lambda:e.emit("loom",True),lambda:e.emit("loom",1.0,key=[]))
print("ok")
