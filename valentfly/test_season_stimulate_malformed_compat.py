import sys, types, numpy as np
fb=types.ModuleType("flybrain"); fb.FlyBrain=object; sys.modules["flybrain"]=fb
res=types.ModuleType("flybrain.reservoir"); res.Trace=object
res.run=lambda brain,steps,encode=None,trace=None: np.ones(steps)
sys.modules["flybrain.reservoir"]=res
enc=types.ModuleType("encode"); enc.Encoder=object; sys.modules["encode"]=enc
import season
class Enc:
    def stimulate(self,seat,strength):
        assert season.STRENGTH_MIN <= strength <= season.STRENGTH_MAX, strength
        return (seat,strength)
assert season.stimulate_and_read(None,None,Enc(),0,10)==1.0
for compat,steps in [(-1,25),(11,25),(float("nan"),25),(True,25),(5,0),(5,-1),(5,True),(5,2.5)]:
    try:
        season.stimulate_and_read(None,None,Enc(),0,compat,steps=steps); raise AssertionError((compat,steps))
    except ValueError: pass
print("ok")
