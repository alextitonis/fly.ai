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
import numpy as np
stub("actions",ActionReader=object); stub("calibrate",MODEL=None,git_sha=lambda:"x")
stub("episode",AMOUNT=0.8,Episodes=object,features=lambda X:np.asarray(X,float))
stub("flybrain"); stub("flybrain.reservoir",Readout=object)
stub("patch",CHANNELS=["loom"],WORD_OF={"loom":"threat"},PatchRunner=object)
stub("readout",BATCH=12,THRESHOLD_MIN_READS=2,clean_set=None,evaluate=None,verdict=lambda m:{})
stub("settings",PRESETS=[{"settings":{}}],breed=lambda a,b,r:{},clean=lambda s:s)
stub("tick",load_model=lambda:None)
import labels as m
class Brain: batch=4
class Eps: brain=Brain(); words=["nothing","threat"]; stim=50
class Runner:
 eps=Eps()
 def run(s,direct,pos,patch_of,settings,seed):
  return {"counts":np.zeros((4,2)),"wing":np.zeros(4),"peak":np.zeros((4,1)),"social":np.zeros((4,1))}
out=m.patch_set(Runner(),1,0,[],"t"); assert out["X"].shape[1]==2
bad(lambda:m.patch_set(Runner(),0,0,[],"t"),lambda:m.patch_set(Runner(),-1,0,[],"t"),
 lambda:m.patch_set(Runner(),1,True,[],"t"),lambda:m.patch_set(Runner(),1,-1,[],"t"),
 lambda:m.patch_set(Runner(),1,0,"abc","t"),lambda:m.patch_set(Runner(),1,0,[42],"t"),
 lambda:m.patch_set(Runner(),1,0,[],"t",draw=42),lambda:m.patch_set(Runner(),1,0,[],""))
print("ok")
