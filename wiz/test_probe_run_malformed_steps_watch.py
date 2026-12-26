import sys,types
import numpy as np
m=types.ModuleType("flybrain");m.FlyBrain=object;sys.modules["flybrain"]=m
import probe
class B:
 n=5;batch=2
 def step(self,inject=None): return [np.array([1]),np.array([1,2])]
 def cells(self,types,side): return np.array([0])
b=B();assert probe.run(b,(),2,np.array([1,2])).tolist()==[[2,2],[0,2]]
for fn in (lambda:probe.run(b,(),-1,np.array([1])),lambda:probe.run(b,(),1,np.array([-1])),
 lambda:probe.run(b,(),1,np.array([5])),lambda:probe.run(b,(),1,np.array([1,1])),
 lambda:probe.cells(b,["LC4"],"X"),lambda:probe.cells(b,"LC4",None),lambda:probe.cells(b,[],None)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
