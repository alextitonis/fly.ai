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

import numpy as np
cv2=stub("cv2",INTER_AREA=0,CAP_PROP_FRAME_COUNT=7,CAP_PROP_POS_FRAMES=1,COLOR_BGR2RGB=4,CV_32F=5,
 resize=lambda img,size,interpolation=None: np.resize(img,(size[1],size[0],3)),
 blur=lambda img,ks: img,Laplacian=lambda img,d: np.zeros_like(img),GaussianBlur=lambda img,ks,s: img,
 cvtColor=lambda img,c: img)
stub("joblib"); stub("torch")
stub("sklearn"); stub("sklearn.linear_model",LogisticRegression=object)
stub("sklearn.pipeline",make_pipeline=lambda *a:None); stub("sklearn.preprocessing",StandardScaler=object)
stub("torchvision"); stub("torchvision.models",MobileNet_V3_Small_Weights=object,mobilenet_v3_small=lambda **k:None)
import smoke as m
assert m.auc(np.array([0.1,0.9]),np.array([0,1]))==1.0
assert m.shoots(["pexels1234501","pexels1234602","other"])==["p0","p0","other"]
assert 0<=m.pale_share(np.full((96,128,3),200,np.uint8))<=1
bad(lambda:m.auc(np.array([0.1,0.2]),np.array([0,0])),lambda:m.auc(np.array([float("nan"),0.9]),np.array([0,1])),
 lambda:m.auc(np.array([0.1,0.9]),np.array([0,2])),lambda:m.auc(np.array([0.1]),np.array([0,1])),
 lambda:m.auc(np.array([True,False]),np.array([0,1])),lambda:m.shoots("pexels12345"),
 lambda:m.shoots(["ok",1]),lambda:m.shoots([""]),lambda:m.shoots(None),
 lambda:m.pale_share(np.zeros((10,10),np.uint8)),lambda:m.pale_share(np.full((96,128,3),np.nan)),
 lambda:m.pale_share("pic"),lambda:m.frames_of("/no/such/clip.mp4"),
 lambda:m.frames_of(__file__,size=(0,10)),lambda:m.frames_of(__file__,size="big"),
 lambda:m.frames_of(None))
print("ok")
