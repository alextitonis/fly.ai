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
import sys
stub("requests",post=lambda *a,**k:(_ for _ in ()).throw(AssertionError("network")),
     get=lambda *a,**k:(_ for _ in ()).throw(AssertionError("network")),
     HTTPError=Exception,RequestException=Exception)
stub("eth_account",Account=object)
stub("eth_utils",keccak=lambda text:b"\x01\x02\x03\x04\x05")
import flyai_keeper as m
assert m.sel("setFlyaiPrice(uint256)")=="0x01020304"
bad(lambda:m.sel(""),lambda:m.sel("garbage"),lambda:m.sel(None),lambda:m.sel("f (uint256)"),
 lambda:m.post(-1,"k"),lambda:m.post(True,"k"),lambda:m.post(2**256,"k"),lambda:m.post(1.5,"k"),
 lambda:m.post(10,""),lambda:m.post(10,None))
for argv in (["x","--bogus"],["x","--loop","extra"],["x","loop"]):
    sys.argv=argv
    try: m.main()
    except SystemExit as e: assert e.code==2
    else: raise AssertionError(argv)
print("ok")
