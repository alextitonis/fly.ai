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

import fly as m
f=m.Fly.__new__(m.Fly); f.p=dict(m.DEFAULT); f.drive={f"{ch}{s}":0.0 for ch in m.SEE for s in "LR"}
f.prev_size={}; f.see={ch:{s:[1] for s in "LR"} for ch in m.SEE}
assert f.inputs([m.Thing(bearing=0.0,size=0.1,kind="target",key="a")])
bad(lambda:f.inputs([m.Thing(bearing=float("nan"),size=0.1,kind="target")]),
 lambda:f.inputs([m.Thing(bearing=0.0,size=float("inf"),kind="target")]),
 lambda:f.inputs([m.Thing(bearing=0.0,size=-0.1,kind="target")]),
 lambda:f.inputs([m.Thing(bearing=0.0,size=0.1,kind="food")]),
 lambda:f.inputs([m.Thing(bearing=True,size=0.1,kind="target")]),
 lambda:f.inputs([m.Thing(bearing=0.0,size=0.1,kind="target",key=[])]),
 lambda:f.inputs([object()]))
print("ok")
