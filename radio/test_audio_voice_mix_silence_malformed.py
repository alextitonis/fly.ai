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
import audio as m
assert m.Voice(1.2,0.5).pitch==1.2
assert np.all(m.mix_turns(1,[np.zeros(2),np.ones(2)])==1)
assert m.to_bytes(np.array([0,1,-1]))==np.array([0,1,-1],"<i2").tobytes()
assert len(m.silence_bytes(0.02,5,22050))==round(5*0.02*22050)*2
bad(lambda:m.Voice(0),lambda:m.Voice(-1),lambda:m.Voice(float("nan")),lambda:m.Voice(True),lambda:m.Voice("1"),
 lambda:m.Voice(1,-0.1),lambda:m.Voice(1,1.1),lambda:m.Voice(1,float("inf")),lambda:m.Voice(1,"1"),
 lambda:m.mix_turns(-1,[np.ones(2)]),lambda:m.mix_turns(True,[np.ones(2),np.zeros(2)]),lambda:m.mix_turns(0,[]),
 lambda:m.mix_turns(0,[np.array([float("nan")])]),lambda:m.mix_turns(0,"ab"),
 lambda:m.to_bytes(np.array([1.5])),lambda:m.to_bytes(np.array([40000])),lambda:m.to_bytes(np.array([[1,2]])),
 lambda:m.to_bytes([1,2]),lambda:m.to_bytes(np.array([True])),
 lambda:m.silence_bytes(0,5,22050),lambda:m.silence_bytes(float("nan"),5,22050),lambda:m.silence_bytes(0.02,-1,22050),
 lambda:m.silence_bytes(0.02,True,22050),lambda:m.silence_bytes(0.02,5,0),lambda:m.silence_bytes(0.02,5,22050.0))
print("ok")
