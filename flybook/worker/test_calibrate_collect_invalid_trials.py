import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import numpy as np
from pathlib import Path
stub('episode',CONFIG={},HERE=Path('/tmp'),ROOT=Path('/tmp'),Episodes=object,features=lambda x:x)
fb=stub('flybrain'); stub('flybrain.reservoir',Readout=object); fb.reservoir=sys.modules['flybrain.reservoir']
import calibrate
def eps(batch): return types.SimpleNamespace(words=['a','b'],brain=types.SimpleNamespace(batch=batch),run=lambda s,seed:(np.zeros((len(s),2)),None))
class T(unittest.TestCase):
    def test_bad(self):
        for trials in (0,-3,2.5,True):
            with self.assertRaises(ValueError): calibrate.collect(eps(4),trials,0,'t')
        with self.assertRaises(ValueError): calibrate.collect(eps(1),4,0,'t')
    def test_good(self):
        X,y=calibrate.collect(eps(4),2,0,'t'); self.assertEqual(X.shape,(4,2))
if __name__=='__main__': unittest.main()
