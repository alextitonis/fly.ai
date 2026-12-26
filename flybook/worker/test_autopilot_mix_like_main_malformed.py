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
import random,sys,signal
signal.setitimer(signal.ITIMER_REAL,5)
stub("requests",Session=object)
import autopilot as m
assert m.mix("#000000","#ffffff")=="#7f7f7f"
assert m.mix("red","#ffffff")=="#e0342c"
assert m.mix("#1234567","#ffffff")=="#e0342c"
assert m.mix(None,"#ffffff")=="#e0342c"
acct=m.Account.__new__(m.Account); acct.api=None; acct.uid="u"; acct.rng=random.Random(0); acct.dry=True
bad(lambda:acct.like(-1),lambda:acct.like(True),lambda:acct.like(1.5),lambda:acct.like("2"))
for argv in (["x","--once","--loop"],["x","--loop","--every","nan"],["x","--loop","--every","-5"],["x","--every","0"]):
    sys.argv=argv
    try: m.main()
    except SystemExit as e: assert e.code==2
    else: raise AssertionError(argv)
print("ok")
