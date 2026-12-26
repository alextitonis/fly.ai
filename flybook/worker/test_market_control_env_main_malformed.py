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

import os
stub("requests",get=lambda *a,**k:None,post=lambda *a,**k:None)
import market_control as m
class Resp:
 def json(self): return [{"paused":False}]
 def raise_for_status(self): pass
m.requests.get=lambda *a,**k:Resp(); m.requests.post=lambda *a,**k:Resp()
os.environ["SUPABASE_URL"]="https://example.test/"; os.environ["SUPABASE_SERVICE_ROLE_KEY"]="key123"
assert m.env()==("https://example.test","key123")
m.sys.argv=["market_control.py","status"]; m.main()
bad(lambda:(os.environ.pop("SUPABASE_URL"),m.env())[1])
os.environ["SUPABASE_URL"]="ftp://example.test"; bad(lambda:m.env())
os.environ["SUPABASE_URL"]="https://example.test"; os.environ["SUPABASE_SERVICE_ROLE_KEY"]="a b"; bad(lambda:m.env())
os.environ["SUPABASE_SERVICE_ROLE_KEY"]="key123"
for argv in (["x","bogus"],["x","status","extra"],["x","resume","extra"],["x","pause","a","b","c","d","e","f","g"]):
    m.sys.argv=argv
    if len(argv)<7: bad(lambda:m.main())
print("ok")
