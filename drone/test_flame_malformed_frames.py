import sys, types, numpy as np
cv2=types.ModuleType("cv2"); cv2.COLOR_RGB2GRAY=0
cv2.cvtColor=lambda f,code: f[...,0]
cv2.blur=lambda g,k: g
sys.modules["cv2"]=cv2
import flame
frame=np.zeros((4,5,3),np.uint8); frame[0,0]=[255,0,0]
mask=flame.hot_mask(frame); assert mask[0,0] and not mask[1,1]
masks,blurred=flame.steady([frame]); assert masks.shape==(1,4,5)
for fn in (lambda: flame.hot_mask(np.zeros((4,5),np.uint8)), lambda: flame.hot_mask(np.zeros((4,5,4),np.uint8)),
           lambda: flame.steady([]), lambda: flame.steady([frame,np.zeros((2,5,3),np.uint8)]),
           lambda: flame.patches([frame]), lambda: flame.patches([])):
    try:
        fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
