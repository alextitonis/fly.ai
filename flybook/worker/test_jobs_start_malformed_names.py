import jobs
assert jobs.start([])==[]
jobs.guarded("x",lambda:None)
for fn in (lambda:jobs.start("keeper"),lambda:jobs.start(["bogus"]),lambda:jobs.start(["keeper","keeper"]),
           lambda:jobs.start([1]),lambda:jobs.start(None),lambda:jobs.guarded("",lambda:None),
           lambda:jobs.guarded("x",None)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
