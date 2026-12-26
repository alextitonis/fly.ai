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

import tempfile, os
import numpy as np
from types import SimpleNamespace as NS
stub("PIL",Image=object,ImageDraw=object,ImageFont=object)
import record as m
calls=[]
class Proc:
 stdin=NS(close=lambda:None)
 def wait(self): calls.append("wait")
m.subprocess=NS(Popen=lambda *a,**k:Proc(),PIPE=object); m.font=lambda *a,**k:object()
fly=NS(see={"chase":{"L":np.arange(16),"R":np.arange(16,32)},"loom":{"L":np.arange(32,40),"R":np.arange(40,48)}},
 steer={"L":np.arange(48,52),"R":np.arange(52,56)},escape_cells={"L":np.arange(56,58),"R":np.arange(58,60)},brain=NS(n=200))
r=m.Recorder(os.path.join(tempfile.mkdtemp(),"clip.mp4"),object(),fly); r.close(); r.close(); assert calls==["wait"]
bad(lambda:m.Recorder("",object(),fly),lambda:m.Recorder(None,object(),fly),lambda:m.Recorder(123,object(),fly),
 lambda:m.Recorder("x.mp4",None,fly),lambda:m.Recorder("x.mp4",object(),None),lambda:m.Recorder("x.mp4",object(),object()))
r2=m.Recorder.__new__(m.Recorder); r2._closed=False; r2.proc=None
bad(lambda:r2.close())
print("ok")
