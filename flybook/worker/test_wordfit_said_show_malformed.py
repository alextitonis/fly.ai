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
stub("actions",ActionReader=object); stub("calibrate",MODEL=__import__("pathlib").Path("."),git_sha=lambda:"x")
stub("episode",Episodes=object,features=lambda X:np.asarray(X,float))
stub("flybrain"); stub("flybrain.reservoir",Readout=object)
stub("labels",RULES={},label=None,patch_set=None,thresholds_at=None)
stub("patch",PatchRunner=object); stub("readout",BATCH=12,clean_set=None,evaluate=None)
stub("settings",PRESETS=[],breed=lambda a,b,r:{},clean=lambda s:s); stub("tick",load_model=lambda:None)
import wordfit as m
class T:
 def predict(s,X): return np.array([[0.1,0.9],[0.8,0.2]])
words=["nothing","threat"]; X=np.zeros((2,2))
assert list(m.said_words(T(),words,{"threat":0.5},X))==["threat",""]
bad(lambda:m.said_words(T(),words,{"threat":float("nan")},X),lambda:m.said_words(T(),words,{"bogus":0.5},X),
 lambda:m.said_words(T(),words,{"threat":1.5},X),lambda:m.said_words(T(),["threat","threat"],{},X),
 lambda:m.said_words(T(),"threat",{},X),lambda:m.said_words(T(),words,{},np.zeros((0,2))))
class TN:
 def predict(s,X): return np.array([[0.1,float("inf")]]*2)
bad(lambda:m.said_words(TN(),words,{},X))
good={"flies":2,"post_rate":0.5,"direct_right":1.0,"postable":["threat"],"precision":{"threat":[0.9,2]},"recall":{"threat":0.5},"posted_share":{"threat":1.0},"true_share":{"threat":0.5}}
m.show("X",good,{"W1":True},np.array(["threat",""]),np.array(["threat","nothing"]))
bad(lambda:m.show("X",{**good,"post_rate":float("nan")},{"W1":True},np.array(["threat"]),np.array(["threat"])),
 lambda:m.show("X",{**good,"flies":0},{"W1":True},np.array(["threat"]),np.array(["threat"])),
 lambda:m.show("X",good,{"W1":True},np.array(["threat"]),np.array(["threat","nothing"])))
print("ok")
