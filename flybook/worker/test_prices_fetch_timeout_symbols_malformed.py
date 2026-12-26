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
stub("requests",get=lambda *a,**k:(_ for _ in ()).throw(AssertionError("network")))
import prices as m
assert m._gecko(5,[])=={}
bad(lambda:m._gecko(float("nan"),[]),lambda:m._gecko(-1,[]),lambda:m._gecko(0,[]),lambda:m._gecko(True,[]),
 lambda:m._gecko(5,["BOGUS"]),lambda:m._gecko(5,"ETH"),lambda:m.fetch(timeout=float("nan")),
 lambda:m.fetch(timeout=-1),lambda:m.fetch(timeout="12"))
print("ok")
