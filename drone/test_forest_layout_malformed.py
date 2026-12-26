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
stub("cv2"); stub("mujoco")
stub("avoid",AVOID_GAIN=0.1,AVOID_TYPES={},TurnAway=object)
stub("eyes",ALL_CAMERAS=[],PixelEyes=object,use_cameras=object,_wrap=lambda a:a)
stub("events",Events=object); stub("flame"); stub("flybrain",FlyBrain=object)
stub("flytalk",rewire=lambda *a:None); stub("follow",TURN_GAIN=0.1,FollowPilot=object,FollowSenses=object)
stub("pilot"); stub("predict",Tracker=object)
stub("sim",CRUISE=1.0,DroneSim=object,Thing=object); stub("sim.world",EYE_FOVY=1.0,MODEL="m",PILLAR_RADIUS=0.2)
import forest as m
m.TREES=2
out=m.layout(3,False,False); assert out["seed"]==3 and len(out["trees"])==2
bad(lambda:m.layout(-1,False,False),lambda:m.layout(True,False,False),lambda:m.layout(1.5,False,False),
 lambda:m.layout(3,"yes",False),lambda:m.layout(3,False,1),lambda:m.layout(3,False,False,film="x"))
print("ok")
