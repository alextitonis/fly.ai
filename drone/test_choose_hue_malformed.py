import sys,types
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m;return m
p=stub("PIL");p.__path__=[];stub("PIL.Image");stub("PIL.ImageDraw");stub("PIL.ImageFont")
s=stub("sim",DroneSim=object,Thing=object);s.__path__=[];stub("sim.world",BEACONS=[],SHIRTS=[])
stub("eyes",ColourEyes=object,hue_of=lambda x:x);stub("brainview",BrainView=object)
stub("follow",TURN_GAIN=0,FollowPilot=object,FollowSenses=object,TopMap=object)
stub("pilot");stub("imprint",KC_OFFSET=0,Colours=object);stub("flybrain",FlyBrain=object);stub("learning")
import choose
assert choose.hue_gap(350,10)==20 and choose.Chooser.key(350)==0
nan=float("nan")
for fn in (lambda:choose.hue_gap(nan,10),lambda:choose.hue_gap(10,float("inf")),
 lambda:choose.hue_gap(True,10),lambda:choose.Chooser.key(nan),lambda:choose.Chooser.key("10")):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
