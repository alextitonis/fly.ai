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

calls=[]; state={"header":"*/3","rows":[{"fly_id":1}]}
class Resp:
    def __init__(self,headers=None): self.headers=headers or {}
    def raise_for_status(self): pass
    def json(self): return state["rows"]
def head(url,**k): return Resp({"Content-Range":state["header"]} if state["header"] is not None else {})
stub("requests",head=head,
     get=lambda url,**k:(calls.append(("get",url)),Resp())[1],
     post=lambda url,**k:(calls.append(("post",url)),Resp())[1],
     delete=lambda url,**k:(calls.append(("delete",url)),Resp())[1])
stub("minds",born=lambda fid,rng,inherit=None:{"fly_id":fid,"traits":{},"learning":{}})
stub("market_control",env=lambda:("https://example.test","k"))
import market_reset as m
sys.argv=["market_reset.py"]; m.main()
bad(lambda:(setattr(sys,"argv",["x","--keep-paused"]),m.main())[1])
for h in ("*/x","*/-1","3","",None):
    state["header"]=h; sys.argv=["market_reset.py"]; bad(lambda:m.main())
state["header"]="*/3"
for rows in ("x",[{"traits":{}}],[{"fly_id":""}],[{"fly_id":True}],[{"fly_id":1,"parents":"x"}],
             [{"fly_id":1,"traits":[]}],[{"fly_id":1,"learning":1}]):
    state["rows"]=rows; calls.clear(); sys.argv=["market_reset.py","--yes"]
    bad(lambda:m.main()); assert not [c for c in calls if c[0]=="delete"]
state["rows"]=[{"fly_id":1,"traits":{"a":1},"parents":[],"learning":{}}]; calls.clear()
sys.argv=["market_reset.py","--yes"]; m.main()
assert len([c for c in calls if c[0]=="delete"])==len(m.TABLES)
print("ok")
