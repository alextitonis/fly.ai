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
stub("flybrain",Blob=object,Eyes=object,FlyBrain=object,Readout=object,Trace=object,run=object)
import numpy as np
from scipy import sparse
import bench_reservoir as m
W=sparse.csr_matrix(np.array([[0.,2.],[1.,0.]]))
assert np.allclose(np.asarray(abs(m.match_input_strength(np.array([4.,1.]),W)).sum(1)).ravel(),[4.,1.])
post,pre=m.random_pairs(np.random.default_rng(0),3,5,np.array([0,1])); assert len(post)==3 and (post!=pre).all()
assert m.redraw_collisions(np.array([0,1]),np.array([1,0]),2,np.random.default_rng(0)).tolist()==[0,1]
bad(lambda:m.match_input_strength(np.array([np.nan,1.]),W),lambda:m.match_input_strength(np.array([-1.,1.]),W),
 lambda:m.match_input_strength(np.array([1.]),W),lambda:m.random_pairs(np.random.default_rng(0),99,5,np.array([0,1])),
 lambda:m.random_pairs(np.random.default_rng(0),1,1,np.array([0])),lambda:m.random_pairs(np.random.default_rng(0),1,5,np.array([0,0])),
 lambda:m.redraw_collisions(np.array([0,5]),np.array([1,0]),2,np.random.default_rng(0)),
 lambda:m.redraw_collisions(np.array([0]),np.array([1,0]),2,np.random.default_rng(0)))
print("ok")
