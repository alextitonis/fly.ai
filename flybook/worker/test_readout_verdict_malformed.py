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
stub("actions",ACTIONS=(),ActionReader=object); stub("calibrate",MODEL="m",git_sha=lambda:"x")
stub("episode",Episodes=object,features=lambda x:x); stub("flybrain"); stub("flybrain.reservoir",Readout=object)
stub("patch",WORD_OF={},PatchRunner=object); stub("settings",PRESETS=[]); stub("tick",load_model=object)
import readout as m
good={"cva_ratio":1.0,"precision":{"a":(0.9,10)},"postable":["a","b","c","d"],"hallucination_rate":0.1,"direct_right":0.7,"buzz_rest":0.2,"buzz_threat":0.9}
assert all(m.verdict(good).values())
bad(lambda:m.verdict({**good,"cva_ratio":float("nan")}),lambda:m.verdict({**good,"direct_right":1.5}),
 lambda:m.verdict({**good,"precision":{}}),lambda:m.verdict({**good,"precision":{"a":(float("nan"),3)}}),
 lambda:m.verdict({k:v for k,v in good.items() if k!="buzz_rest"}),lambda:m.verdict({**good,"hallucination_rate":-0.1}))
print("ok")
