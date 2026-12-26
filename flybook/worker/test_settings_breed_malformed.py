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
import random
import settings as m
out=m.breed({"senses":{"eyes":1.5}},{},random.Random(0)); assert isinstance(out,dict)
bad(lambda:m.breed("abc",{},random.Random(0)),lambda:m.breed({},None,random.Random(0)),
 lambda:m.breed([1],{},random.Random(0)),lambda:m.breed({},{},None),lambda:m.breed({},{},42))
print("ok")
