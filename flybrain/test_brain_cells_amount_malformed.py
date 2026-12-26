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
    if pkg not in sys.modules:
        p=types.ModuleType(pkg); p.__path__=[]; sys.modules[pkg]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m
import numpy as np
stub("numba",njit=lambda *a,**k:(lambda f:f),prange=range,get_num_threads=lambda:1)
stub("scipy"); stub("scipy.sparse",load_npz=lambda *a:None,diags=lambda *a:None,csc_matrix=object,csr_matrix=object)
stub("pkg.data",DATA=".",ensure_data=lambda d:d)
m=load_pkg("brain","brain.py")
b=m.FlyBrain.__new__(m.FlyBrain)
b.cell_type=np.array(["DNa02","LC4"]); b.superclass=None; b.side=np.array(["L","R"]); b.batch=2; b.xp=np
assert list(b.cells(["DNa02"],"L"))==[0] and b._amount([0.1,0.2]).shape==(1,2) and float(b._amount(0.5))==0.5
bad(lambda:b.cells([],None),lambda:b.cells([""],"L"),lambda:b.cells(["DNa02"],"X"),lambda:b.cells("DNa02","L"),
 lambda:b._amount(float("nan")),lambda:b._amount([0.1,0.2,0.3]),lambda:b._amount([[0.1,0.2]]),lambda:b._amount(True))
print("ok")
