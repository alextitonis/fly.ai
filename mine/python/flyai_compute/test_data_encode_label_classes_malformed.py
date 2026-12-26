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
import data as m
assert m.decode_shard(m.encode_shard([[1.0],[2.0]],[0,1],classes=3))["y_dim"]==3
assert m.decode_shard(m.encode_shard(np.array([[1.0],[2.0]]),np.array([0.5,1.5])))["y"]==[[0.5],[1.5]]
assert m.label_classes([0,2],[1])==3 and m.label_classes([0.5]) is None and m.label_classes(None) is None
bad(lambda:m.encode_shard([[True],[2.0]],[0,1]),lambda:m.encode_shard([["1"],[2.0]],[0,1]),
 lambda:m.encode_shard([[float("nan")],[2.0]],[0,1]),lambda:m.encode_shard([[float("inf")]],[0]),
 lambda:m.encode_shard(np.array([[True],[False]]),[0,1]),
 lambda:m.encode_shard(np.array([[float("nan")],[2.0]]),[0,1]),
 lambda:m.encode_shard([[1.0],[2.0]],[0,True]),lambda:m.encode_shard([[1.0],[2.0]],[0,1],classes=True),
 lambda:m.encode_shard([[1.0],[2.0]],[0,1],classes=2.5),lambda:m.encode_shard([[1.0],[2.0]],[0,1],classes=0),
 lambda:m.encode_shard([[1.0],[2.0]],[0,float("nan")]),lambda:m.encode_shard([[1.0],[2.0]],["0","1"]),
 lambda:m.encode_shard("ab",[0,1]),lambda:m.encode_shard(None,[0]),
 lambda:m.label_classes([0,True]),lambda:m.label_classes([0,-1]),lambda:m.label_classes(np.array([0,-1])),
 lambda:m.label_classes(np.array([True,False])),lambda:m.label_classes("01"))
print("ok")
