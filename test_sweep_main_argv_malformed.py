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
import numpy as np
stub("flybrain",FlyBrain=lambda:(_ for _ in ()).throw(AssertionError("brain loaded")))
stub("flybrain.eyes",Eyes=object,blob_for=lambda *a:None)
import sweep as m
for argv in (["x","-1"],["x","0"],["x","14"],["x","1.5"],["x","2","extra"],["x","abc"]):
    sys.argv=argv
    try: m.main()
    except SystemExit: pass
    else: raise AssertionError(argv)
print("ok")
