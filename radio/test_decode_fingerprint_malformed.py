import sys,types,os,importlib.util
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def load(modname,filename):
    spec=importlib.util.spec_from_file_location(modname,os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[modname]=m; spec.loader.exec_module(m); return m

stub("flybrain"); stub("flybrain.reservoir",Readout=object)
stub("flytalk",BIN_S=0.1,CONTEXTS=[("a",)],NAMES=["a"],sound_of=lambda x,r:x,speak=None,windows=lambda dt:(1,1))
m=load("decode","decode.py")
assert m.fingerprint(0.02,8,7)["trials"]==8
bad(lambda:m.fingerprint(float("nan"),8,7),lambda:m.fingerprint(float("inf"),8,7),
 lambda:m.fingerprint(0,8,7),lambda:m.fingerprint(-0.02,8,7),lambda:m.fingerprint(True,8,7),
 lambda:m.fingerprint("0.02",8,7),lambda:m.fingerprint(0.02,0,7),lambda:m.fingerprint(0.02,-1,7),
 lambda:m.fingerprint(0.02,True,7),lambda:m.fingerprint(0.02,8.0,7),lambda:m.fingerprint(0.02,"8",7),
 lambda:m.fingerprint(0.02,8,-1),lambda:m.fingerprint(0.02,8,True),lambda:m.fingerprint(0.02,8,1.5),
 lambda:m.fingerprint(0.02,8,"7"))
print("ok")
