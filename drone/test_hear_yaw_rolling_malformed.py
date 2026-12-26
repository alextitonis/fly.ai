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
stub("flybrain",FlyBrain=object); stub("flytalk",rewire=lambda *a:None)
stub("pilot",ESCAPE_SPIKES=4,ESCAPE_WINDOW=10,GROUPS={},TURN_GAIN=0.05,WIND_DN=[],WIND_TURN=0.01,WINDOW=10)
import numpy as np, hear as h
t=np.zeros((2,5,8)); t[0,:,0]=1
assert h.yaw(t).shape==(2,) and h.rolling(t,[0],5).tolist()==[5.0,0.0]
bad(lambda:h.yaw(np.zeros((2,5))),lambda:h.yaw(np.full((1,2,8),np.nan)),lambda:h.yaw(np.zeros((0,5,8))),
 lambda:h.rolling(t,[0],0),lambda:h.rolling(t,[0],6),lambda:h.rolling(t,[],2),lambda:h.rolling(t,[0,0],2),
 lambda:h.rolling(t,[8],2),lambda:h.rolling(t,[-1],2),lambda:h.rolling(np.full((1,2,8),np.inf),[0],1))
print("ok")
