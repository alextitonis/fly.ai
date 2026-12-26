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
stub("actions",ACTIONS=[],ActionReader=object); stub("calibrate",MODEL=None,git_sha=lambda:"x")
stub("episode",Episodes=object,features=lambda X:np.asarray(X,float))
stub("flybrain"); stub("flybrain.reservoir",Readout=object)
stub("patch",WORD_OF={},PatchRunner=object); stub("settings",PRESETS=[]); stub("tick",load_model=lambda:None)
import readout as m
class T:
 def predict(s,X): return np.array([[0.1,0.9],[0.8,0.2]])
class R:
 def read(s,X,wing): return [[],[]]
words=["nothing","threat"]; X=np.zeros((2,2)); wing=np.zeros(2)
truth=np.array(["threat","nothing"]); hit=np.array(["threat",""])
out=m.evaluate(T(),words,["threat"],{"threat":0.5},R(),X,wing,truth,hit)
assert out["flies"]==2 and out["precision"]["threat"]==[1.0,1]
bad(lambda:m.evaluate(T(),words,["threat"],{},R(),X,wing,truth,hit),
 lambda:m.evaluate(T(),words,["bogus"],{"bogus":0.5},R(),X,wing,truth,hit),
 lambda:m.evaluate(T(),words,["threat"],{"threat":float("nan")},R(),X,wing,truth,hit),
 lambda:m.evaluate(T(),words,"threat",{"threat":0.5},R(),X,wing,truth,hit),
 lambda:m.evaluate(T(),words,["threat"],{"threat":0.5},R(),X,wing[:1],truth,hit),
 lambda:m.evaluate(T(),words,["threat"],{"threat":0.5},R(),X,wing,truth[:1],hit))
class TN:
 def predict(s,X): return np.array([[0.1,float("nan")]]*2)
bad(lambda:m.evaluate(TN(),words,["threat"],{"threat":0.5},R(),X,wing,truth,hit))
print("ok")
