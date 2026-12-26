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
import bench_flybrain as m
for argv in (["x","--steps","0"],["x","--steps","-1"],["x","--warmup","-1"],["x","--batches","0"],
             ["x","--batches","1,-2"],["x","--batches","1,1"],["x","--batches",""],["x","--batches","1.5"]):
    sys.argv=argv
    try: m.main()
    except SystemExit as e: assert e.code==2
    else: raise AssertionError(argv)
print("ok")
