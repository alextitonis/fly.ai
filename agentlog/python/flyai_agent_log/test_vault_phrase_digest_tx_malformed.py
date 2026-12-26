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

import hashlib
class K:
    def __init__(self,data=b""): self.data=data
    def digest(self): return hashlib.sha256(self.data).digest()
crypto=stub("Crypto"); stub("Crypto.Hash",keccak=types.SimpleNamespace(new=lambda digest_bits=256,data=b"":K(data)))
crypto.Hash=sys.modules["Crypto.Hash"]
class Mn:
    def __init__(self,lang): self.wordlist=[f"w{i}" for i in range(2048)]
    def generate(self,n): return " ".join(["w0"]*24)
stub("mnemonic",Mnemonic=Mn)
import vault as m
A="0x"+"11"*20; B="0x"+"22"*20; KEY="0x"+"33"*32
assert m.normalize("  Abandon   ABILITY ")=="abandon ability"
assert m.phrase_valid(123) is False and m.phrase_valid(["w0"]*24) is False
assert m.withdraw_digest(A,0,KEY,[A],[5],B,100,KEY).startswith("0x")
assert m.withdraw_tx([A],[5],B,100,[KEY]*m.LEN,KEY)["to"]==m.VAULT
assert m.deposit_eth_tx(5)["value"]==5 and m.approve_tx(A,5)["to"]==A and m.deposit_tx(A,5)["to"]==m.VAULT
bad(lambda:m.normalize(123),lambda:m.normalize(["a","b"]),lambda:m.seed_of(123),
 lambda:m.withdraw_digest(A,0,KEY,[A,B],[5],B,100,KEY),lambda:m.withdraw_digest(A,0,KEY,[],[],B,100,KEY),
 lambda:m.withdraw_digest(A,0,KEY,A,[5],B,100,KEY),lambda:m.withdraw_digest(A,0,KEY,[A],[True],B,100,KEY),
 lambda:m.withdraw_digest(A,0,KEY,[A],[1.5],B,100,KEY),lambda:m.withdraw_digest(A,True,KEY,[A],[5],B,100,KEY),
 lambda:m.withdraw_digest(A,0,KEY,[A],[5],B,100.5,KEY),
 lambda:m.withdraw_tx([A,B],[5],B,100,[KEY]*m.LEN,KEY),lambda:m.withdraw_tx([A],[5],B,100,[KEY]*3,KEY),
 lambda:m.withdraw_tx([A],[5],B,100,KEY,KEY),
 lambda:m.deposit_eth_tx(True),lambda:m.deposit_eth_tx(1.5),lambda:m.deposit_eth_tx(-1),lambda:m.deposit_eth_tx("5"),
 lambda:m.approve_tx("not-an-address",5),lambda:m.approve_tx(A,1.5),lambda:m.deposit_tx(A,-1))
print("ok")
