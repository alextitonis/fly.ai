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
stub("settings",PRESETS=[{"settings":{"senses":{}}}],breed=lambda a,b,r:{},clean=lambda s:s)
stub("tick",load_model=lambda:None)
import labels as m
class R:
 def __init__(s,v): s.v=v
 def random(s): return s.v
 def integers(s,n,size=None): return np.zeros(size,int) if size else 0
assert m.draw_settings(R(0.1),[])=={}
assert m.draw_settings(R(0.9),[{"senses":{}}])=={"senses":{}}
class T:
 def predict(s,X): return np.array([[0.1,0.9]]*6)
words=["nothing","threat"]; X=np.zeros((6,2)); truth=np.array(["threat"]*6)
assert m.thresholds_at(T(),words,X,truth,0.95)=={"threat":0.9}
bad(lambda:m.draw_settings(R(0.9),"abc"),lambda:m.draw_settings(R(0.9),{"a":{}}),
 lambda:m.draw_settings(R(0.9),[42]),lambda:m.draw_settings(R(1.5),[]),lambda:m.draw_settings(R(float("nan")),[]),
 lambda:m.draw_settings(None,[]),lambda:m.thresholds_at(T(),words,X,truth,float("nan")),
 lambda:m.thresholds_at(T(),words,X,truth,1.5),lambda:m.thresholds_at(T(),words,X,truth,True),
 lambda:m.thresholds_at(T(),words,X,truth[:3],0.9),lambda:m.thresholds_at(T(),["threat","threat"],X,truth,0.9),
 lambda:m.thresholds_at(T(),words,np.zeros((0,2)),np.array([]),0.9))
class TN:
 def predict(s,X): return np.array([[0.1,float("nan")]]*6)
bad(lambda:m.thresholds_at(TN(),words,X,truth,0.9))
print("ok")
