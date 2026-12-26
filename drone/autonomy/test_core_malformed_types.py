import core, math
assert abs(core.wrap(0.5)-0.5)<1e-9 and core.Pose(0,0,1,0,0).xy.tolist()==[0,0]
assert core.Command(1,0,0).as_dict()["forward"]==1
assert core.Detection("fire",1,2,0.9,0,"cam").confidence==0.9
for fn in (lambda: core.wrap(float("nan")), lambda: core.Command(forward=float("inf")),
           lambda: core.Pose(float("nan"),0,1,0,0), lambda: core.Pose(0,0,1,0,0,sigma=-1),
           lambda: core.GpsFix(0,0,0,-1,0), lambda: core.Motion(0,0,0,float("nan"),1,0),
           lambda: core.Detection("fire",0,0,1.5,0,"cam"), lambda: core.Detection("fire",0,0,float("nan"),0,"cam")):
    try:
        fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
