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
from types import SimpleNamespace as NS
import encode as m
ct=np.array(["ORN_A"]*20+["ORN_B"]*20+["ORN_C"]*20)
brain=NS(cell_type=ct,superclass=None)
assert m.pick_seat_types(brain,2)==["ORN_A","ORN_B"]
bad(lambda:m.pick_seat_types(brain,0),lambda:m.pick_seat_types(brain,-1),
 lambda:m.pick_seat_types(brain,True),lambda:m.pick_seat_types(brain,2.0),
 lambda:m.pick_seat_types(brain,"2"),lambda:m.pick_seat_types(None,2),
 lambda:m.pick_seat_types(NS(cell_type=["ORN_A"]*20,superclass=None),1),
 lambda:m.pick_seat_types(NS(cell_type=ct.reshape(3,-1),superclass=None),1),
 lambda:m.pick_seat_types(NS(cell_type=ct,superclass=np.array(["sensory"])),1),
 lambda:m.pick_seat_types(NS(superclass=None),1))
print("ok")
