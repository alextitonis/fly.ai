import sys,types,numpy as np,pathlib
pa=types.ModuleType("pyarrow");fe=types.ModuleType("pyarrow.feather");pa.feather=fe
sys.modules["pyarrow"]=pa;sys.modules["pyarrow.feather"]=fe
f=types.ModuleType("flybrain");f.DATA=pathlib.Path(".");f.FlyBrain=object;sys.modules["flybrain"]=f
import inject as i
class B:
 dt=0.5;n=2;visual=np.array([0])
 def reset(self,seed): pass
 def stimulate(self,target,strength): pass
 def step(self,drive=None): return np.array([0])
assert i.run(B(),np.array([0]),0.3,{"g":np.array([0])},1)=={"g":2.0}
nan=float("nan")
for fn in (lambda:i.run(B(),np.array([0]),nan,{"g":np.array([0])},1),
 lambda:i.run(B(),np.array([0]),-1,{"g":np.array([0])},1),lambda:i.run(B(),np.array([0]),0.3,{"g":np.array([0])},-1),
 lambda:i.run(B(),np.array([9]),0.3,{"g":np.array([0])},1),lambda:i.run(B(),None,0,{},1),
 lambda:i.run(B(),None,0,{"g":np.array([9])},1)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
