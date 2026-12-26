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
stub("feedflow"); stub("launches"); stub("minds",FEE_LOG_BY={}); stub("episode",AMOUNT=1,DT=1)
stub("settings",clean=lambda x:x); stub("prices",TOKENS=[])
import market as m
assert m.learning_of("all")=={"dopamine":True,"memory":True,"tubes":True}
assert m.learning_of("none")=={"dopamine":False,"memory":False,"tubes":False}
assert m.calibrate_max(1.0,2,4)==1.0 and m.value({"eth":10,"holdings":{"A":{"qty":2}}},{"A":3.0})==16.0
bad(lambda:m.learning_of(""),lambda:m.learning_of(None),lambda:m.learning_of("none,dopamine"),
 lambda:m.calibrate_max(float("nan"),2,4),lambda:m.calibrate_max(1.0,0,4),lambda:m.calibrate_max(1.0,2,0),
 lambda:m.calibrate_max(1.0,True,4),lambda:m.value({"eth":10,"holdings":{"A":{"qty":2}}},{}),
 lambda:m.value({"eth":float("nan"),"holdings":{}},{}),lambda:m.value({"eth":10,"holdings":{"A":{"qty":-1}}},{"A":3.0}),
 lambda:m.value({"eth":10,"holdings":{"A":{"qty":1}}},{"A":float("inf")}))
print("ok")
