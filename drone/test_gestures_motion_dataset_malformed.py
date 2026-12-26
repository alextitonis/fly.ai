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
def load_pkg(modname,filename,pkg="pkg"):
    import importlib.util
    parts=pkg.split(".")
    for i in range(len(parts)):
        q=".".join(parts[:i+1])
        if q not in sys.modules:
            p=types.ModuleType(q); p.__path__=[]; sys.modules[q]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m

import numpy as np, types
cv2=stub("cv2",LINE_AA=0,INTER_AREA=0,
 GaussianBlur=lambda img,ks,s: img,rectangle=lambda *a,**k:None,ellipse=lambda *a,**k:None,line=lambda *a,**k:None,
 resize=lambda img,size,interpolation=None: (img.reshape(size[1],img.shape[0]//size[1],size[0],img.shape[1]//size[0]).mean((1,3)) if img.ndim==2 else img.reshape(6,8,8,8,img.shape[2]).mean((1,3))))
stub("flybrain",FlyBrain=object); stub("flybrain.data",DATA=".")
import gestures as m
clip=np.zeros((3,m.H,m.W),np.float32); clip[1,10:20,10:20]=1
assert m.motion(clip).shape==(3,2,4,m.H,m.W)
assert m.no_brain_features(np.stack([clip,clip])).shape==(2,384)
clips,labels=m.dataset(1,0,False); assert clips.shape==(7,m.FRAMES,m.H,m.W) and len(labels)==7
bad(lambda:m.motion(np.zeros((3,10,10))),lambda:m.motion(np.full((3,m.H,m.W),np.nan)),
 lambda:m.motion(np.zeros((3,m.H,m.W),bool)),lambda:m.motion(np.full((3,m.H,m.W),2.0)),
 lambda:m.no_brain_features(np.zeros((2,3,10,10))),lambda:m.no_brain_features("clips"),
 lambda:m.rendered_clip("wave",np.random.default_rng(0)),lambda:m.rendered_clip("still",0),
 lambda:m.rendered_clip("still",np.random.default_rng(0),hard="yes"),
 lambda:m.dataset(-1,0,False),lambda:m.dataset(0,0,False),lambda:m.dataset(1.5,0,False),
 lambda:m.dataset(1,-1,False),lambda:m.dataset(1,0,"hard"),lambda:m.dataset(True,0,False))
print("ok")
