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

stub("flytalk",CONTEXTS={"baseline":1,"mate":2,"threat":3,"food":4})
import channels as m
m.assign_columns(); assert m.by_id("static").id=="static"; assert m.show_for_column(0).id=="static"
bad(lambda:m.by_id(1),lambda:m.by_id(""),lambda:m.by_id(None),lambda:m.by_id(True),
 lambda:m.show_for_column(True),lambda:m.show_for_column(1.0),lambda:m.show_for_column(-1),
 lambda:m.show_for_column("0"),lambda:m.show_for_column(None))
print("ok")
