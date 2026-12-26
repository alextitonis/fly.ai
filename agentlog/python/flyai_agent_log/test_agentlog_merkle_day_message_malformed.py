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

import hashlib
from types import SimpleNamespace as NS
class K:
    def __init__(self,data=b""): self.data=data
    def digest(self): return hashlib.sha256(self.data).digest()
stub("Crypto"); stub("Crypto.Hash",keccak=NS(new=lambda digest_bits=256,data=b"":K(data)))
stub("dilithium_py"); stub("dilithium_py.ml_dsa",ML_DSA_65=object)
m=load_pkg("agentlog","__init__.py")
root="0x"+"ab"*32
assert m.merkle_root(["a","b"]).startswith("0x")
assert '"agent":1' in m.day_message(1,"2026-12-26",2,root)
assert '"fly":1' in m.fly_message(1,"2026-12-26",2,root)
bad(lambda:m.merkle_root([1]),lambda:m.merkle_root("ab"),lambda:m.merkle_root([None]),
 lambda:m.day_message(True,"2026-12-26",2,root),lambda:m.day_message(1.5,"2026-12-26",2,root),
 lambda:m.day_message(1,"2026-13-99",2,root),lambda:m.day_message(1,"26-12-2026",2,root),
 lambda:m.day_message(1,"2026-12-26",-1,root),lambda:m.day_message(1,"2026-12-26",float("nan"),root),
 lambda:m.day_message(1,"2026-12-26",2,"ab"),lambda:m.day_message(1,"2026-12-26",2,"0x"+"zz"*32),
 lambda:m.fly_message(True,"2026-12-26",2,root),lambda:m.fly_message(1,"2026-12-26",-1,root),
 lambda:m.fly_message(1,"nope",2,root),lambda:m.fly_message(1,"2026-12-26",2,None))
print("ok")
