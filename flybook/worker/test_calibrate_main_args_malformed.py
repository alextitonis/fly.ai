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
stub("episode",CONFIG={"senses":{}},HERE=__import__("pathlib").Path("."),ROOT=__import__("pathlib").Path("."),
     Episodes=lambda **kw:(_ for _ in ()).throw(AssertionError("brain loaded")),features=lambda X:X)
stub("flybrain"); stub("flybrain.reservoir",Readout=object)
import calibrate as m
for argv in (["x","--train","0"],["x","--test","-1"],["x","--per-batch","0"],["x","--per-batch","-2"]):
    sys.argv=argv
    try: m.main()
    except SystemExit as e: assert e.code==2
    else: raise AssertionError(argv)
print("ok")
