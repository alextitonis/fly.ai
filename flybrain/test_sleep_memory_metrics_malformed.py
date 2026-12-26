import sys, types, os, importlib.util, numpy as np
D=os.path.dirname(os.path.abspath(__file__))
pkg=types.ModuleType("pkg"); pkg.__path__=[D]; sys.modules["pkg"]=pkg
res=types.ModuleType("pkg.reservoir"); res.fit_ridge=lambda *a,**k: None; sys.modules["pkg.reservoir"]=res
spec=importlib.util.spec_from_file_location("pkg.sleep",os.path.join(D,"sleep.py"))
m=importlib.util.module_from_spec(spec); sys.modules["pkg.sleep"]=m; spec.loader.exec_module(m)
assert m.neg_mse(np.array([1.0,2.0]),np.array([1.0,2.0]))==0.0
assert m.r2(np.array([1.0,2.0,3.0]),np.array([1.0,2.0,3.0]))==1.0
assert m.Memory(cap=10,hold_out=0.1).cap==10
for fn in (lambda: m.neg_mse(np.ones(3),np.ones(1)), lambda: m.r2(np.array([1.0,float("nan")]),np.ones(2)),
           lambda: m.neg_mse(np.array([]),np.array([])), lambda: m.Memory(cap=0), lambda: m.Memory(cap=True),
           lambda: m.Memory(hold_out=1.5), lambda: m.Memory(hold_out=float("nan"))):
    try:
        fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
