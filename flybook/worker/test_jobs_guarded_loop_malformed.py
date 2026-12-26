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
import jobs as m
m.time.sleep=lambda s:(_ for _ in ()).throw(KeyboardInterrupt)
m.guarded("x",lambda:None)
bad(lambda:m.guarded("x",42),lambda:m.guarded("",lambda:None),lambda:m.guarded(None,lambda:None),
 lambda:m.autopilot_loop(float("nan")),lambda:m.autopilot_loop(-5),lambda:m.autopilot_loop(0),
 lambda:m.autopilot_loop(True),lambda:m.autopilot_loop("300"),lambda:m.autopilot_loop(float("inf")))
print("ok")
