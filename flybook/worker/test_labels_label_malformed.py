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
stub("actions",ActionReader=object); stub("calibrate",MODEL="m",git_sha=lambda:"x")
stub("episode",AMOUNT=1,Episodes=object,features=lambda x:x)
stub("flybrain"); stub("flybrain.reservoir",Readout=object)
stub("patch",CHANNELS=("a","b"),WORD_OF={"a":"wa","b":"wb"},PatchRunner=object)
stub("readout",BATCH=12,THRESHOLD_MIN_READS=5,clean_set=object,evaluate=object,verdict=object)
stub("settings",PRESETS=[],breed=object,clean=lambda x:x); stub("tick",load_model=object)
import numpy as np, labels as m
d={"peak":np.array([[0.5,0.1],[0.0,0.0]]),"total":np.array([[0.5,0.1],[0.0,0.0]]),"hit":["",""]}
assert m.label(d,("peak",0.2)).tolist()==["wa","nothing"]
bad(lambda:m.label(d,("bogus",0.2)),lambda:m.label(d,("peak",float("nan"))),lambda:m.label(d,("peak",-1)),
 lambda:m.label(d,("peak",)),lambda:m.label({"peak":np.zeros((2,3)),"total":np.zeros((2,2)),"hit":["",""]},("peak",0.2)),
 lambda:m.label({"peak":np.full((2,2),np.nan),"total":np.zeros((2,2)),"hit":["",""]},("peak",0.2)))
print("ok")
