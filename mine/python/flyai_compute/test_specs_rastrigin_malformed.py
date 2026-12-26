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

import specs as m
assert m.rastrigin()=={"builtin":"rastrigin"}; assert m.rastrigin([0.0,1])["target"]==[0.0,1]
bad(lambda:m.rastrigin([]),lambda:m.rastrigin([float("nan")]),lambda:m.rastrigin([float("inf")]),
 lambda:m.rastrigin([True]),lambda:m.rastrigin(["0"]),lambda:m.rastrigin("ab"),lambda:m.rastrigin([None]))
print("ok")
