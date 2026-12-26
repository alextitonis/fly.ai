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

import numpy as np
from pathlib import Path
from types import SimpleNamespace as NS
class Sess:
    def __init__(self): self.headers={}
stub("requests",Session=Sess,utils=NS(quote=lambda s:s))
stub("chain"); stub("launches",pair=lambda a,b:(a,b)); stub("market"); stub("minds")
stub("settings",FREE_FLIES=1)
stub("actions",ACTIONS={},MIN_EXTRA=0,PROFILE_SAMPLES=0,Z_MIN=0,ActionReader=object,profile_key=lambda *a:"")
stub("patch",CHANNELS=[],REACH=0,SOCIAL_MIN=0,TRACE_GROUPS=[],WORD_OF={},PatchRunner=object)
stub("duels"); stub("mating")
stub("calibrate",MODEL=None,git_sha=lambda:"")
stub("episode",CONFIG={},HERE=Path("/tmp"),Episodes=object,features=lambda *a:None)
stub("flybrain",__version__="0"); stub("flybrain.reservoir",Readout=object)
import tick as m
s=m.SupabaseStore("https://example.supabase.co","key123"); assert s.base.endswith("/rest/v1")
s._req=lambda *a,**k:[]
assert s.market_history(5)==[]
bad(lambda:m.SupabaseStore("","k"),lambda:m.SupabaseStore("ftp://x","k"),lambda:m.SupabaseStore("https://x",""),
 lambda:m.SupabaseStore(None,"k"),lambda:s.recent_owners(float("nan")),lambda:s.recent_owners(-1),lambda:s.recent_owners(True),
 lambda:s.market_history(0),lambda:s.market_history(-3),lambda:s.market_history(2.5),lambda:s.market_history(True))
print("ok")
