import os,sys,unittest,math,types
sys.path.insert(0,os.path.dirname(__file__))
def stub(name,**attrs):
 m=types.ModuleType(name)
 for k,v in attrs.items(): setattr(m,k,v)
 sys.modules[name]=m; return m
from pathlib import Path
stub('actions',ACTIONS=[],ActionReader=object); stub('calibrate',MODEL=Path('/tmp'),git_sha=lambda:'x')
stub('episode',Episodes=object,features=lambda x:x)
fb=stub('flybrain'); stub('flybrain.reservoir',Readout=object); fb.reservoir=sys.modules['flybrain.reservoir']
stub('patch',WORD_OF={},PatchRunner=object); stub('settings',PRESETS=[])
stub('tick',load_model=None)
import readout
import numpy as np
class Tr:
    def __init__(self,probs): self.probs=np.array(probs,float)
    def predict(self,X): return self.probs
class T(unittest.TestCase):
    def test_bad(self):
        tr=Tr([[0.1,float('inf')]]*6)
        out=readout.pick_thresholds(tr,['nothing','threat'],np.zeros((6,2)),np.array(['threat']*6))
        self.assertEqual(out,{})
    def test_good(self):
        tr=Tr([[0.1,0.9]]*6)
        out=readout.pick_thresholds(tr,['nothing','threat'],np.zeros((6,2)),np.array(['threat']*6))
        self.assertEqual(out,{'threat':0.9})
if __name__=='__main__': unittest.main()
