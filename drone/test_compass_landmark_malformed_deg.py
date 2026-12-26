import sys, types, numpy as np
fb=types.ModuleType("flybrain"); fb.FlyBrain=object; sys.modules["flybrain"]=fb
ft=types.ModuleType("flytalk"); ft.rewire=lambda *a,**k: None; sys.modules["flytalk"]=ft
import compass
drive=compass.landmark(np.array([0.0,90.0]),0.0)
assert drive[0]>0 and drive[1]<drive[0], drive
for deg in (np.array([float("nan")]), np.array([float("inf")]), np.array([[0.0,float("nan")]])):
    try:
        compass.landmark(deg,0.0); raise AssertionError(deg)
    except ValueError: pass
print("ok")
