import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
from pathlib import Path
stub('actions',ActionReader=object); stub('calibrate',MODEL=Path('/tmp'),git_sha=lambda:'x')
stub('episode',Episodes=object,features=lambda x:x)
fb=stub('flybrain'); stub('flybrain.reservoir',Readout=object); fb.reservoir=sys.modules['flybrain.reservoir']
stub('labels',RULES={},label=None,patch_set=None,thresholds_at=None)
stub('patch',PatchRunner=object)
stub('readout',BATCH=12,clean_set=None,evaluate=None)
stub('settings',PRESETS=[{'settings':{}}],breed=lambda a,b,rng:{},clean=lambda s:s)
stub('tick',load_model=None)
import wordfit
import numpy as np
class T(unittest.TestCase):
    def test_bad(self):
        for seed in range(5):
            self.assertEqual(wordfit.draw_live(np.random.default_rng(seed),[]),{})
    def test_good(self):
        rng=types.SimpleNamespace(random=lambda:0.1,integers=lambda n:0)
        self.assertEqual(wordfit.draw_live(rng,[{'senses':{'eyes':2.0}}]),{'senses':{'eyes':2.0}})
if __name__=='__main__': unittest.main()
