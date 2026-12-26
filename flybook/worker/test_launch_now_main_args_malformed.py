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
from types import SimpleNamespace as NS
calls=[]
class Store:
    def __init__(self,url,key): calls.append("store")
    def market_paused(self): return False
    def _req(self,*a,**k): calls.append(a); return []
    def minds(self,ids): return []
stub("launches",MIN_ETH_TO_LAUNCH=0.1,TRUST={},COIN_KEYS=[],launch_coin=None,make_image=None)
stub("minds",ensure=None,born=None)
stub("tick",SupabaseStore=Store,now_iso=lambda:"2026-01-01T00:00:00Z")
import launch_now as m
m.time=NS(sleep=lambda s:None)
os.environ["SUPABASE_URL"]="https://example.test"; os.environ["SUPABASE_SERVICE_ROLE_KEY"]="k"
sys.argv=["launch_now.py","1","--wait","0"]; m.main(); assert "store" in calls
n=len(calls)
def run(*argv):
    sys.argv=["launch_now.py",*argv]; m.main()
bad(lambda:run("0"),lambda:run("-2"),lambda:run("1","--wait","-1"),lambda:run("1","--wait","nan"),
    lambda:run("1","--wait","inf"),lambda:run("--fly",""),lambda:run("--fly","a b"),
    lambda:run("--fly","a","--fly","a"))
assert len(calls)==n
print("ok")
