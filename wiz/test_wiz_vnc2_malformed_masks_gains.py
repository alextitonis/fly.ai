import sys,types,numpy as np
f=types.ModuleType("flybrain");f.FlyBrain=object;sys.modules["flybrain"]=f
pr=types.ModuleType("probe");pr.groups=lambda b:{};sys.modules["probe"]=pr
vn=types.ModuleType("vnc");vn.measure=vn.motor_keys=vn.verdict=lambda *a:None;sys.modules["vnc"]=vn
import vnc2 as v
class B:
 n=3;superclass=np.array(["descending_neuron","vnc_intrinsic","vnc_motor"])
 indptr=np.array([0,1,2,2]);indices=np.array([1,2]);weights=np.ones(2)
dn,pm=v.masks(B());assert dn.tolist()==[True,False] and pm.tolist()==[False,True]
b=B();v.configure(b,np.ones(2),dn,pm,4.0,2.0);assert b.weights.tolist()==[4.0,2.0]
nan=float("nan")
class Bad(B): indptr=np.array([0,2,1,2])
class Bad2(B): indices=np.array([1,9])
for fn in (lambda:v.configure(B(),np.ones(2),dn,pm,nan,1),lambda:v.configure(B(),np.ones(2),dn,pm,1,-2),
 lambda:v.configure(B(),np.ones(2),dn,pm,0,1),lambda:v.masks(Bad()),lambda:v.masks(Bad2()),
 lambda:v.configure(B(),np.ones(3),np.ones(3,bool),np.ones(3,bool),1,1)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
