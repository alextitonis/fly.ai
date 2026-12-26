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

import hashlib, importlib.util
class K:
    def __init__(self,data=b""): self.data=data
    def digest(self): return hashlib.sha256(self.data).digest()
crypto=stub("Crypto"); stub("Crypto.Hash",keccak=types.SimpleNamespace(new=lambda digest_bits=256,data=b"":K(data)))
crypto.Hash=sys.modules["Crypto.Hash"]
stub("dilithium_py"); stub("dilithium_py.ml_dsa",ML_DSA_65=object)
import os; spec=importlib.util.spec_from_file_location("agentlog_init",os.path.join(os.path.dirname(__file__),"__init__.py")); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
log={"trades":["2026-12-26T00:00:00Z|BTC|buy|1|10|0|0|0"],"signature":"0x"+"ab"*40,
     "root":"0x"+"22"*32,"message":"root 0x"+"22"*32}
assert m.tamper(log,"trade")["trades"]!=log["trades"]
assert m.tamper(log,"signature")["signature"]!=log["signature"]
assert m.tamper(log,"root")["root"]!=log["root"]
assert m.attestation_leaf("msg","0x"+"ab"*10).startswith("0x")
seen=[]; m._get_json=lambda url: seen.append(url) or {"ok":True}
assert m.fetch_log("2026-12-26",fly=3)=={"ok":True} and "/fly/3/days/2026-12-26" in seen[-1]
assert m.fetch_log("2026-12-26",agent=4)=={"ok":True} and "/agents/4/" in seen[-1]
bad(lambda:m.tamper(log,"bogus"),lambda:m.tamper(log,""),lambda:m.tamper({**log,"signature":"0xab"},"signature"),
 lambda:m.tamper({**log,"trades":"one line"},"trade"),lambda:m.tamper({**log,"trades":["a|b"]},"trade"),
 lambda:m.tamper({**log,"message":"no root here"},"root"),lambda:m.tamper("log","trade"),
 lambda:m.attestation_leaf(123,"0x"+"ab"*10),lambda:m.attestation_leaf("msg",""),
 lambda:m.attestation_leaf("msg","0xzz"),lambda:m.attestation_leaf("msg","0xabc"),lambda:m.attestation_leaf("msg",123),
 lambda:m.fetch_log("2026-12-26"),lambda:m.fetch_log("2026-12-26",fly=1,agent=2),
 lambda:m.fetch_log("2026-12-26",fly=True),lambda:m.fetch_log("2026-12-26",fly=-1),
 lambda:m.fetch_log("2026-12-26",agent=1.5),lambda:m.fetch_log("2026-02-30",fly=1),
 lambda:m.fetch_log("2026-12-26",fly=1,server=""),lambda:m.fetch_log("2026-12-26",fly=1,server="not a url"))
print("ok")
