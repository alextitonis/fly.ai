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
class Mn:
 def __init__(self,lang): self.wordlist=["abandon"]*2048
 def generate(self,n): return " ".join(["abandon"]*24)
stub("mnemonic",Mnemonic=Mn)
import vault as m
seed=b"\x01"*32; ctx="0x"+"00"*32; digest="0x"+"11"*32
sig=m.sign(seed,0,ctx,digest); assert len(sig)==67
assert m.verify_key_hash(ctx,digest,sig)==m.key_hash(seed,0,ctx)
bad(lambda:m.key_hash(b"short",0,ctx),lambda:m.key_hash("00"*32,0,ctx),lambda:m.key_hash(seed,True,ctx),
 lambda:m.key_hash(seed,0.5,ctx),lambda:m.key_hash(seed,-1,ctx),lambda:m.key_hash(seed,0,"zz"),
 lambda:m.sign(b"short",0,ctx,digest),lambda:m.sign(seed,-1,ctx,digest),lambda:m.sign(seed,0,ctx,"zz"),
 lambda:m.verify_key_hash(ctx,digest,"x"*67),lambda:m.verify_key_hash(ctx,digest,sig[:66]),
 lambda:m.verify_key_hash(ctx,digest,["zz"]*67),lambda:m.verify_key_hash(ctx,digest,[123]*67),
 lambda:m.verify_key_hash("zz",digest,sig))
print("ok")
