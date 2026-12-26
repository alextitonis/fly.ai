import sys,types,importlib.util,pathlib
import numpy as np
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m;return m
stub("scipy");stub("scipy.sparse");pkg=stub("fb");pkg.__path__=[]
stub("fb.brain",FlyBrain=object);stub("fb.data",ensure_data=lambda d:d)
spec=importlib.util.spec_from_file_location("fb.web",pathlib.Path(__file__).with_name("web.py"))
web=importlib.util.module_from_spec(spec);sys.modules["fb.web"]=web;spec.loader.exec_module(web)
assert web._varints(np.array([0,127,128,300]))==bytes([0,127,128,1,172,2])
for fn in (lambda:web._varints(np.array([-1])),lambda:web._varints(np.array([1.5])),
 lambda:web._varints(np.array([1<<35])),lambda:web._varints(np.array([[1]])),
 lambda:web._varints(np.array([True])),lambda:web.export_web("",sensory_input="yes"),
 lambda:web.export_web("x",sensory_input=1)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
