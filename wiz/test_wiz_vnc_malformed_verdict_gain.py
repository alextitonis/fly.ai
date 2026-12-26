import sys,types,numpy as np
f=types.ModuleType("flybrain");f.FlyBrain=object;sys.modules["flybrain"]=f
pr=types.ModuleType("probe");pr.STEPS=10;pr.groups=lambda b:{};pr.run=lambda *a:None;sys.modules["probe"]=pr
import vnc as v
keys=["wing L","wing R","mid"]
def row(a,b,c): return {k:{"delta":d,"t":5.0} for k,d in zip(keys,(a,b,c))}
m={"rest":{"groups":{k:1.0 for k in keys},"vnc_mean":5.0,"vnc_saturated":0.0},
 "DNg100":row(5,0,0),"DNp01":row(0,5,0),"MDN":row(0,0,5),"DNa02 L":row(5,0,0),"DNa02 R":row(0,5,0)}
assert v.verdict(m,keys)["pass"] is True and v.motor_keys({"wing L":[],"DNg100":[]})==["wing L"]
class B: weights=np.ones(3)
b=B();v.configure(b,np.ones(3),np.array([True,False,False]),2.0);assert b.weights[0]==2.0
nan=float("nan");bad={**m,"DNg100":row(nan,0,0)}
for fn in (lambda:v.verdict(bad,keys),lambda:v.verdict(m,[]),lambda:v.verdict(m,"wing L"),
 lambda:v.motor_keys({}),lambda:v.motor_keys({"DNg100":[]}),
 lambda:v.configure(B(),np.ones(3),np.ones(3,bool),nan),lambda:v.configure(B(),np.ones(3),np.ones(3,bool),-1),
 lambda:v.configure(B(),np.ones(2),np.ones(2,bool),2.0)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
