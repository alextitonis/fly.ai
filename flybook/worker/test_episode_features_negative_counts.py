import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
import numpy as np
stub('fastbrain',FastBrain=object); stub('flybrain',FlyBrain=object); stub('flytalk',WING_MN=[])
stub('settings',DIAL_LEVELS={},DIALS=[],SENSE_OF={},clean=lambda s:s)
import episode
class T(unittest.TestCase):
    def test_bad(self):
        for bad in ([-2.0],[float('nan')],[float('inf')],[-0.5]):
            with self.assertRaises(ValueError): episode.features(np.array(bad))
    def test_good(self):
        self.assertAlmostEqual(float(episode.features(np.array([0.0]))[0]),0.0)
if __name__=='__main__': unittest.main()
