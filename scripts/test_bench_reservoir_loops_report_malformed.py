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
from scipy import sparse
stub("flybrain",Blob=object,Eyes=object,FlyBrain=object,Readout=object,Trace=object,run=lambda *a,**k:None)
import bench_reservoir as m
W=sparse.csr_matrix(np.array([[1.,0],[2.,0]]))
assert m.self_loop_count(W)==1 and m.mixed_sign_columns(sparse.csr_matrix(np.array([[1.,-1.],[ -2.,1.]])))==2
m.report_paired("digits","a","b",[0.8,0.9],[0.7,0.8])
bad(lambda:m.self_loop_count(np.eye(2)),lambda:m.self_loop_count(sparse.csr_matrix(np.ones((2,3)))),
 lambda:m.self_loop_count(sparse.csr_matrix(np.array([[float("nan"),0.],[0,1.]]))),
 lambda:m.mixed_sign_columns(np.eye(2)),lambda:m.mixed_sign_columns(sparse.csr_matrix(np.ones((2,3)))),
 lambda:m.mixed_sign_columns(sparse.csr_matrix(np.array([[float("inf"),0.],[0,1.]]))),
 lambda:m.report_paired("","a","b",[1,2],[1,2]),lambda:m.report_paired("t","a","b",[1,2],[1]),
 lambda:m.report_paired("t","a","b",[1,float("nan")],[1,2]),lambda:m.report_paired("t","a","b",[1],[1]),
 lambda:m.report_paired("t","a","b",["1",2],[1,2]),lambda:m.report_paired("t","a","b",[True,2],[1,2]))
print("ok")
