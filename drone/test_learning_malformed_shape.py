import numpy as np, learning
learning.reset(); v=learning.value([1],np.ones((1,4),np.float32),4); assert v.shape==(1,)
learning.learn([1],[1.0],4)
for fn in (lambda: learning.of(2,0), lambda: learning.of(2,True), lambda: learning.of(2,2.5),
           lambda: learning.learn([1,2],[1.0],4), lambda: learning.value([1,2],np.ones((1,4),np.float32),4),
           lambda: learning.value([1],np.ones((1,3),np.float32),4)):
    try:
        fn(); raise AssertionError(fn)
    except ValueError: pass
print("ok")
