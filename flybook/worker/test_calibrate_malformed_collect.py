import sys,types,numpy as np,pathlib
ep=types.ModuleType("episode");ep.CONFIG={};ep.HERE=pathlib.Path(".");ep.ROOT=pathlib.Path(".")
ep.Episodes=object;ep.features=lambda x:x;sys.modules["episode"]=ep
fb=types.ModuleType("flybrain");res=types.ModuleType("flybrain.reservoir");res.Readout=object
fb.reservoir=res;sys.modules["flybrain"]=fb;sys.modules["flybrain.reservoir"]=res
import calibrate as c
class Brain: batch=2
class Eps:
 words=["a","b"];brain=Brain()
 def run(self,stim,seed): return np.ones((2,3)),None
X,y=c.collect(Eps(),1,0,"train");assert X.shape==(2,3) and y.tolist()==[0,1]
for fn in (lambda:c.collect(Eps(),1,-1,"train"),lambda:c.collect(Eps(),1,0,123),
 lambda:c.collect(Eps(),0,0,"train"),lambda:c.collect(Eps(),1.5,0,"train"),
 lambda:c.collect(Eps(),True,0,"train")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
