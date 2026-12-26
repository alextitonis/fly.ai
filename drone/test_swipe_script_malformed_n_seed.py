import sys,types
def stub(n,**a):
 m=types.ModuleType(n);[setattr(m,k,v) for k,v in a.items()];sys.modules[n]=m;return m
stub("cv2");stub("mujoco");p=stub("PIL");p.__path__=[]
stub("PIL.Image");stub("PIL.ImageDraw");stub("PIL.ImageFont")
stub("gestures");stub("reflex",DEAD=0,OFFSET=0,TYPES=[]);stub("brainview",BrainView=object)
stub("sim",CRUISE=0,DroneSim=object);stub("flybrain",FlyBrain=object)
import swipe
out=swipe.script(2,0);assert len(out)==8 and out.count("swipe left")==2
for fn in (lambda:swipe.script(-1,0),lambda:swipe.script(1.5,0),lambda:swipe.script(True,0),
 lambda:swipe.script(1,-1),lambda:swipe.recorded(""),lambda:swipe.recorded(None)):
    try: fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
