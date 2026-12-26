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
class Mnemonic:
    def __init__(self,lang): self.wordlist=[]
    def generate(self,n): return ""
stub("mnemonic",Mnemonic=Mnemonic)
import vault as m
owner="0x"+"11"*20
assert len(m.digits("0x"+"ab"*32))==67
assert m.key_context(owner,0).startswith("0x")
bad(lambda:m.digits("ab"*32),lambda:m.digits("0x"+"ab"*31),lambda:m.digits("0x"+"zz"*32),
 lambda:m.digits(123),lambda:m.digits(""),
 lambda:m.key_context(owner,True),lambda:m.key_context(owner,-1),lambda:m.key_context(owner,1.5),
 lambda:m.key_context(owner,1<<64),lambda:m.key_context(owner,0,chain_id=0),
 lambda:m.key_context(owner,0,chain_id=True),lambda:m.key_context(owner,0,chain_id="4663"),
 lambda:m.key_context("11"*20,0),lambda:m.key_context(owner,0,vault="0x1234"))
print("ok")
