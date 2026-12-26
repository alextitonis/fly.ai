import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
stub('requests'); stub('chain'); stub('launches'); stub('market'); stub('minds')
stub('settings',FREE_FLIES=1)
stub('actions',ACTIONS=[{'key':'jumped'}],MIN_EXTRA=3.0,PROFILE_SAMPLES=12,Z_MIN=3.0,ActionReader=object,profile_key=lambda s:'')
stub('patch',CHANNELS=[],REACH=0.2,SOCIAL_MIN=0.02,TRACE_GROUPS=[],WORD_OF={},PatchRunner=object)
stub('duels'); stub('mating')
from pathlib import Path
stub('calibrate',MODEL=Path('/tmp'),git_sha=lambda:'x')
stub('episode',CONFIG={},HERE=Path('/tmp'),Episodes=object,features=lambda x:x)
fb=stub('flybrain',__version__='0'); stub('flybrain.reservoir',Readout=object); fb.reservoir=sys.modules['flybrain.reservoir']
import tick
import numpy as np
class T(unittest.TestCase):
    def test_bad(self):
        rng=np.random.default_rng(1)
        self.assertEqual(tick.draw({'threat':float('inf'),'mate':True},['threat','mate'],rng),'nothing')
        self.assertEqual(tick.draw({'threat':float('inf'),'mate':1.0},['threat','mate'],rng),'mate')
    def test_good(self):
        self.assertEqual(tick.draw({'threat':1.0},['threat'],np.random.default_rng(1)),'threat')
if __name__=='__main__': unittest.main()
