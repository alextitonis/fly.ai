import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('numba',njit=lambda **k: (lambda f: f))
stub('flybrain',FlyBrain=object)
import fastbrain
import numpy as np
def brain():
    b=fastbrain.FastBrain.__new__(fastbrain.FastBrain)
    b.device='cpu'; b.n=3; b.batch=2; b._current=None
    b.indptr=np.array([0,1,1,1]); b.indices=np.array([1]); b.weights=np.array([2.0])
    return b
class T(unittest.TestCase):
    def test_bad(self):
        for fired in ([-1],[6],[100],[0.5]):
            with self.assertRaises(ValueError): brain().synaptic_input(np.array(fired))
    def test_good(self):
        out=brain().synaptic_input(np.array([0]))
        self.assertEqual(float(out[1,0]),2.0); self.assertEqual(float(out.sum()),2.0)
if __name__=='__main__': unittest.main()
