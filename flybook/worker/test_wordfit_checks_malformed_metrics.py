import sys, types
mods={"actions":{"ActionReader":object},"calibrate":{"MODEL":__import__("pathlib").Path("/tmp"),"git_sha":lambda:""},
 "episode":{"Episodes":object,"features":lambda x:x},"labels":{"RULES":{},"label":lambda *a:None,
 "patch_set":lambda *a:None,"thresholds_at":lambda *a:None},"patch":{"PatchRunner":object},
 "readout":{"BATCH":1,"clean_set":lambda *a:None,"evaluate":lambda *a:None},
 "settings":{"PRESETS":[],"breed":lambda *a:{},"clean":lambda s:s},"tick":{"load_model":lambda *a:None}}
for n,a in mods.items():
    m=types.ModuleType(n); [setattr(m,k,v) for k,v in a.items()]; sys.modules[n]=m
fb=types.ModuleType("flybrain"); fb.__path__=[]; sys.modules["flybrain"]=fb
res=types.ModuleType("flybrain.reservoir"); res.Readout=object; sys.modules["flybrain.reservoir"]=res
import numpy as np, wordfit
m={"precision":{"wind":[0.9,10]},"postable":["wind"],"direct_right":0.8}
truth=np.array(["nothing","threat"]); hit=np.array(["","threat"]); said=np.array(["","threat"])
assert all(wordfit.checks(m,truth,hit,said).values())
for fn in (lambda:wordfit.checks({**m,"direct_right":2},truth,hit,said),
           lambda:wordfit.checks({**m,"direct_right":float("nan")},truth,hit,said),
           lambda:wordfit.checks({**m,"precision":{"wind":[1.5,10]}},truth,hit,said),
           lambda:wordfit.checks({**m,"precision":{"wind":[0.9,-1]}},truth,hit,said),
           lambda:wordfit.checks(m,truth,hit[:1],said),lambda:wordfit.checks([],truth,hit,said)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
