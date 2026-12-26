import sys, types, hashlib
crypto=types.ModuleType("Crypto"); hashm=types.ModuleType("Crypto.Hash")
class K:
    def __init__(self,data=b""): self.data=data
    def digest(self): return hashlib.sha256(self.data).digest()
hashm.keccak=types.SimpleNamespace(new=lambda digest_bits=256,data=b"": K(data))
crypto.Hash=hashm; sys.modules["Crypto"]=crypto; sys.modules["Crypto.Hash"]=hashm
mn=types.ModuleType("mnemonic")
class Mnemonic:
    def __init__(self,lang): self.wordlist=[str(i) for i in range(2048)]
    def generate(self,n): return " ".join(["0"]*24)
mn.Mnemonic=Mnemonic; sys.modules["mnemonic"]=mn
import vault
assert vault._uint(5)==(5).to_bytes(32,"big")
for v in (True,1.9,"5",None):
    try:
        vault._uint(v); raise AssertionError(v)
    except ValueError: pass
print("ok")
