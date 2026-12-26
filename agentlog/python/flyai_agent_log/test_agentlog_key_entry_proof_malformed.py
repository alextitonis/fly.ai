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
class ML:
 @staticmethod
 def key_derive(s): return b"p"*32,b"s"*32
 @staticmethod
 def sign(sk,msg,deterministic=True): return b"x"*32
 @staticmethod
 def verify(pk,msg,sig): return True
stub("dilithium_py"); stub("dilithium_py.ml_dsa",ML_DSA_65=ML)
import __init__ as m
assert m.generate_key("00"*32)["seed"]=="0x"+"00"*32
assert m.agent_file_entry("0xAB12",["0x"+"11"*20])["postQuantum"]["publicKey"]=="0xab12"
leaf=m.leaf_of(None,"hi","00"*32); assert m.root_from_proof(leaf,[])==leaf
assert m.leaf_of("pq-leaf-v2","hi","00"*32)!=leaf
bad(lambda:m.generate_key(""),lambda:m.generate_key(0),lambda:m.generate_key("zz"*32),lambda:m.generate_key("00"*31),
 lambda:m.agent_file_entry(""),lambda:m.agent_file_entry(None),lambda:m.agent_file_entry("not hex"),
 lambda:m.agent_file_entry("0xabc"),lambda:m.agent_file_entry("0xab12","0x"+"11"*20),
 lambda:m.agent_file_entry("0xab12",[123]),lambda:m.leaf_of("pq-leaf-v9","hi","00"*32),
 lambda:m.leaf_of(None,123,"00"*32),lambda:m.leaf_of("pq-leaf-v2","hi","zz"),
 lambda:m.root_from_proof("zz",[]),lambda:m.root_from_proof(leaf,[{"hash":"00"*32,"left":"yes"}]),
 lambda:m.root_from_proof(leaf,[{"hash":"00","left":True}]),lambda:m.root_from_proof(leaf,"x"))
print("ok")
