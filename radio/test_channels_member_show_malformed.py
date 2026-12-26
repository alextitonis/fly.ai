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

stub("flytalk",CONTEXTS={"baseline":{},"mate":{},"threat":{},"food":{}})
import channels as m
assert m.Member("fly","Nobody","baseline",pitch=1.0,tone=0.0).name=="Nobody"
assert len(m.assign_columns())==5
assert m.Show("x","X","tag",[m.Member("fly","A","food")]).noise==0.03
bad(lambda:m.Member("","A","food"),lambda:m.Member("fly","","food"),lambda:m.Member("fly","A",["food"]),
 lambda:m.Member("fly","A","food",pitch=0),lambda:m.Member("fly","A","food",pitch=float("nan")),
 lambda:m.Member("fly","A","food",pitch=True),lambda:m.Member("fly","A","food",tone=1.1),
 lambda:m.Member("fly","A","food",tone=-0.1),lambda:m.Member("fly","A","food",tone="1"),
 lambda:m.Show("","X","tag",[m.Member("fly","A","food")]),
 lambda:m.Show("x","X","tag",[]),lambda:m.Show("x","X","tag",["A"]),
 lambda:m.Show("x","X","tag",[m.Member("fly","A","food")],noise=-1),
 lambda:m.Show("x","X","tag",[m.Member("fly","A","food")],noise=float("nan")),
 lambda:m.Show("x","X","tag",[m.Member("fly","A","food"),m.Member("fly","B","mate")],turn_seconds=(1,float("nan"))),
 lambda:m.Show("x","X","tag",[m.Member("fly","A","food"),m.Member("fly","B","mate")],turn_seconds=(1,)),
 lambda:m.Show("x","X","tag",[m.Member("fly","A","food"),m.Member("fly","B","mate")],turn_seconds="ab"))
print("ok")
