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
stub("launches",STRANGER=0.1,TRUST={"friends":0.5},social_strength=lambda t,s:t)
stub("market",RANGE_V2={"target":(0,1),"threat":(0,1),"wind":(0,1)},
     run_brains=lambda eps,reader,settings,drives,rest,seed:[[{"key":"turned"}] for _ in settings])
stub("actions",ActionReader=object); stub("episode",Episodes=object); stub("settings",clean=lambda s:s)
import social_dose_check as m
assert m.rates(None,None,[{}],"target",0.5,0,1)["turned"]==1.0
bad(lambda:m.rates(None,None,[{}],"bogus",0.5,0,1),lambda:m.rates(None,None,[{}],"target",float("nan"),0,1),
 lambda:m.rates(None,None,[{}],"target",-1,0,1),lambda:m.rates(None,None,[{}],"target",0.5,True,1),
 lambda:m.rates(None,None,[{}],"target",0.5,0,0),lambda:m.rates(None,None,[],"target",0.5,0,1),
 lambda:m.rates(None,None,"abc","target",0.5,0,1))
for argv in (["x","f.json","--flies","0"],["x","f.json","--flies","-1"],["x","f.json","--episodes","0"],["x","f.json","--seed","-1"]):
    sys.argv=argv
    try: m.main()
    except SystemExit as e: assert e.code==2
    else: raise AssertionError(argv)
print("ok")
