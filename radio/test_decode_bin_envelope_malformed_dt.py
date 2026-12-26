import sys, types, numpy as np
fb=types.ModuleType("flybrain"); res=types.ModuleType("flybrain.reservoir")
res.Readout=object; fb.reservoir=res; sys.modules["flybrain"]=fb; sys.modules["flybrain.reservoir"]=res
ft=types.ModuleType("flytalk"); ft.BIN_S=0.1; ft.CONTEXTS={}; ft.NAMES=["a"]
ft.sound_of=lambda *a: None; ft.speak=lambda *a,**k: None; ft.windows=lambda dt:(1,1)
sys.modules["flytalk"]=ft
import decode
assert decode.bin_envelope(np.ones((2,10)),0.05).shape==(2,5)
for loud,dt,kw in [(np.ones((2,10)),0,{}),(np.ones(10),0.05,{}),
                   (np.full((1,4),float("nan")),0.05,{}),(np.ones((1,4)),float("inf"),{}),
                   (np.ones((1,4)),0.05,{"bin_s":-1})]:
    try:
        decode.bin_envelope(loud,dt,**kw); raise AssertionError((loud,dt,kw))
    except ValueError: pass
print("ok")
