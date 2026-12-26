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
class K:
 def __init__(self,data=b""): self.data=data
 def digest(self): return hashlib.sha256(self.data).digest()
stub("Crypto"); stub("Crypto.Hash",keccak=type("H",(),{"new":staticmethod(lambda digest_bits,data:K(data))}))
stub("dilithium_py"); stub("dilithium_py.ml_dsa",ML_DSA_65=object)
import __init__ as m
line=m.trade_line("2026-12-26T00:00:00.000Z","FLY","buy",qty=1,usd=2.5,price=3,tx="abc",tag="t")
assert line.endswith("|FLY|buy|1|2.5|3|abc|t")
assert m.trade_line(0,"FLY","sell",chain="eip155:4663",token="0x"+"11"*20).count("|")==9
bad(lambda:m.trade_line(0,"","buy"),lambda:m.trade_line(0,123,"buy"),lambda:m.trade_line(0,"FLY",""),
 lambda:m.trade_line(0,"FLY",None),lambda:m.trade_line(0,"FLY","buy",qty=True),
 lambda:m.trade_line(0,"FLY","buy",usd=False),lambda:m.trade_line(0,"FLY","buy",price=[]),
 lambda:m.trade_line(0,"FLY","buy",tx=123),lambda:m.trade_line(0,"FLY","buy",tag=None),
 lambda:m.trade_line(0,"FLY","buy",chain="4663",token="0x"+"11"*20),
 lambda:m.trade_line(0,"FLY","buy",chain="eip155:4663",token="nope"),
 lambda:m.trade_line(float("nan"),"FLY","buy"),lambda:m.trade_line(True,"FLY","buy"))
print("ok")
